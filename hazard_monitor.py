# -*- coding: utf-8 -*-
"""
hazard_monitor.py - זיהוי סכנה ברקע מתוך מקטעי הקול שהמאזין הקולי כבר קולט (voice_trigger_module).

- לא פותח את המיקרופון בפעם השנייה: מקבל את אותם מקטעים (VAD - רק כשיש קול), ומריץ עליהם את audio_intel
  בתהליכון נפרד. תור באורך 1: אם הניתוח עסוק - המקטע מדולג (אסור לעכב את זיהוי מילות הקוד).
- זמין רק כשהמאזין הקולי פעיל. כשהוא כבוי - אין זיהוי ברקע (status() אומר זאת במפורש).
- מהר: כל חלון של 1.5 ש' מנותח ברגע שהוקלט, בלי לחכות לסוף הצעקה (phrase_stream.py, feed_window). אותם חלונות,
  אותם מודלים ואותם ספים כמו בניתוח של המקטע השלם, ולכן אותן החלטות - רק מוקדם יותר. מקטע אחד = צליל אחד במד
  הסכנה ובמונה של ההתראה, גם אם נשמע בכמה חלונות.
- רגישות לפי אזור (area_risk): באזור מסוכן יותר הסף לצלילים נמוך יותר. בלי צליל אין התראה, ובלי נתוני אזור - סף רגיל.
- אין שמירת אודיו. רק מטא-דאטה של הזיהוי עוברת ל-hazard_alerts.
- תוצאה -> AlertManager -> on_alert(kind, alert) לממשק, או רישום בלבד (חלונות כבויים / מצב לא מתאים).
"""
import collections
import queue
import threading
import time

import area_risk
import hazard_alerts as HA

MIN_SECONDS = 0.5
MAX_SECONDS = 6.0
WINDOW_S = 1.5
QUEUE_WINDOWS = 4                        # חלונות שמחכים לניתוח; כשהמחשב עמוס מוותרים על הישן ביותר
MAX_FPS_PER_ALERT = 8                    # fingerprints kept per danger-sound popup (false-alarm memory)


def load_sequence_rule():
    """כלל "רצף צעקות" (research_tools/shout_sequence.py). קיים רק אם עמד בקריטריון; אחרת None."""
    import json
    import os
    import config
    p = config.resource_path("models", "shout_sequence.json")
    try:
        with open(p, encoding="utf-8") as fh:
            r = json.load(fh)
        return r if {"k", "t_low", "s_low", "span_s"} <= set(r) else None
    except (OSError, ValueError):
        return None


VOICE_LIKE = ("distress_voice", "scream", "danger_sound")      # danger_meter.VOICE_KINDS


class HazardMonitor:
    def __init__(self, username, can_show=lambda: (True, None), on_alert=None, analyze=None, prefs_fn=None, area_fn=None,
                 walking_fn=None, on_sounds=None):
        self.username = username
        self.can_show = can_show                 # () -> (bool, סיבה) - מצב המנוע (SOS/שקט/כיבוי מדומה)
        self.on_alert = on_alert or (lambda kind, alert: None)
        self.prefs_fn = prefs_fn or (lambda: HA.load_prefs(username))
        self._analyze = analyze
        self.area_fn = area_fn or (lambda: None)  # () -> area_risk.lookup(...) או None (סף רגיל)
        # () -> האם המשתמש/ת בדרך עכשיו ("ליווי הביתה" פעיל). בלי מנוע: לא בדרך
        self.walking_fn = walking_fn or (lambda: False)
        self._fps = {}                           # alert id -> (model, [fingerprints]) of the windows that popped it up
        self.manager = HA.AlertManager()
        # on_sounds(): נוסף צליל סכנה - המד במסך הבית מתעדכן מיד ולא בסיבוב הבא
        self.on_sounds = on_sounds or (lambda: None)
        self._q = queue.Queue(maxsize=QUEUE_WINDOWS)
        self._speech = collections.deque()       # החלטות של danger_speech: לא נזרקות גם כשהמחשב עמוס
        self._stop = threading.Event()
        self._thread = None
        self.stats = {"chunks": 0, "skipped_busy": 0, "analyzed": 0, "detections": 0, "remembered_false_alarm": 0}
        self.sequence_rule = load_sequence_rule()
        self._sounds = []                        # צלילי סכנה אחרונים למד הסכנה (danger_meter): סוג וזמן בלבד, בזיכרון
        self._soft = []                          # (זמן, האם "כמעט-צעקה") לחלונות האחרונים

    # ------------------------------------------------------------ false-alarm memory (false_alarm_memory.py)
    def _remembered(self, sd):
        if sd.get("fingerprint") is None or sd.get("score") is None:
            return False                                    # YAMNet fallback model: no fingerprints, no memory
        try:
            import false_alarm_memory as FAM
            return FAM.remembered(self.username, sd["fingerprint"], sd["score"], sd.get("model"))
        except Exception:  # noqa: BLE001 - a broken memory never hides an alert
            return False

    def _keep_fps(self, alert, fps):
        if not fps:
            return
        if len(self._fps) > 20:                             # alerts nobody answered: keep the newest only
            self._fps = dict(list(self._fps.items())[-10:])
        model, have = self._fps.get(alert["id"], (fps[0][0], []))
        self._fps[alert["id"]] = (model, (have + [f for m, f in fps if m == model])[:MAX_FPS_PER_ALERT])

    def forget_alert(self, alert, false_alarm):
        """The user answered this popup. On "false alarm" its windows' fingerprints go to the memory (if enabled).
        Returns how many were remembered."""
        model, fps = self._fps.pop(alert.get("id"), (None, []))
        if false_alarm:                              # גם מד הסכנה שוכח: צחוק שסומן "התראת שווא" לא משאיר "לא בטוח"
            cat = alert.get("category")
            gone = VOICE_LIKE if cat in VOICE_LIKE else (cat,)
            self._sounds = [s for s in self._sounds if s["category"] not in gone]
        if not false_alarm or not fps:
            return 0
        try:
            if not self.prefs_fn().get("danger_sound_memory", True):
                return 0
            import false_alarm_memory as FAM
            FAM.add(self.username, fps, model)
            return len(fps)
        except Exception:  # noqa: BLE001 - the response itself was recorded already
            return 0

    # ------------------------------------------------------------ קלט
    def feed(self, audio_data, phrase=None, done=0):
        """נקרא מתהליכון המאזין. לא חוסם. phrase + done: המקטע הסתיים, ו-done החלונות הראשונים כבר הגיעו ב-feed_window."""
        self.stats["chunks"] += 1
        if phrase is not None:
            self._put((phrase, audio_data, done))
        elif self._q.empty():
            self._put((None, audio_data, 0))
        else:
            self.stats["skipped_busy"] += 1

    def feed_window(self, phrase, samples):
        """חלון מלא מתוך מקטע שעוד נמשך. נקרא מתהליכון המיקרופון. לא חוסם."""
        self._put((phrase, samples, None))

    def report_speech(self, det):
        """החלטה של danger_speech (שיח אלים). עוברת באותו מסלול של שאר ההתראות."""
        self._speech.append(det)

    def _put(self, item):
        while True:
            try:
                self._q.put_nowait(item)
                return
            except queue.Full:
                try:
                    self._q.get_nowait()
                    self.stats["skipped_busy"] += 1
                except queue.Empty:
                    pass

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def running(self):
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    # ------------------------------------------------------------ עיבוד
    def _loop(self):
        while not self._stop.is_set():
            try:
                while self._speech:
                    self._emit([self._speech.popleft()], [], self._area(), time.time())
            except Exception:  # noqa: BLE001
                pass
            try:
                item = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                phrase, data, done = item
                if phrase is None:
                    self.process(data)
                elif done is None:
                    self._process_windows([data], 16000, time.time(), phrase)
                else:
                    self._process_rest(data, done, phrase)
            except Exception:  # noqa: BLE001 - כשל בניתוח לא מפיל את המאזין
                pass

    def _run_analyze(self, x, sr, area=None):
        if self._analyze is not None:
            return self._analyze(x, sr)
        import audio_intel
        # the sound-danger model's threshold follows the same area as the YAMNet categories (area_fn); unknown -> base
        return audio_intel.analyze(x, sr, area_ratio=area_risk.sound_ratio(area))

    def process(self, audio_data, now=None):
        """מקטע אחד -> אפס או יותר החלטות. מחזיר רשימת (kind, alert) לבדיקות."""
        import speech_local
        x, sr = speech_local.audio_data_to_float(audio_data)
        if len(x) < MIN_SECONDS * sr:
            return []
        return self._process_windows(self._windows(x, sr), sr, time.time() if now is None else now)

    @staticmethod
    def _windows(x, sr):
        """חלונות של 1.5 ש' (כמו במדידה): כל חלון מנותח לבד; הדו"ח החזק קובע, וכל חלון נספר לכלל הרצף"""
        x = x[-int(MAX_SECONDS * sr):]
        n = int(WINDOW_S * sr)
        wins = [x[i:i + n] for i in range(0, len(x), n)]
        if len(wins) > 1 and len(wins[-1]) < n // 2:
            wins.pop()
        return wins

    def _process_rest(self, audio_data, done, phrase, now=None):
        """סוף המקטע: רק החלונות שעוד לא נותחו תוך כדי."""
        import speech_local
        x, sr = speech_local.audio_data_to_float(audio_data)
        now = time.time() if now is None else now
        out = [] if len(x) < MIN_SECONDS * sr else self._process_windows(self._windows(x, sr)[done:], sr, now, phrase)
        for s in self._sounds:
            if s.get("phrase") == phrase:
                s["until"] = now                 # danger_meter: "חזרה" נמדדת מסוף המקטע הקודם
        return out

    def _process_windows(self, wins, sr, now, phrase=None):
        area = self._area()
        reps = []
        for j, w in enumerate(wins):
            r = self._run_analyze(w, sr, area)
            self.stats["analyzed"] += 1
            if not r or (r.get("quality") or {}).get("status") == "unavailable":
                continue
            reps.append(area_risk.apply_to_report(r, area))
            self._note_soft(r, now - (len(wins) - 1 - j) * WINDOW_S)
        if not reps:
            return []
        rep = max(reps, key=lambda r: (len(r.get("events") or []), bool((r.get("distress") or {}).get("detected"))))
        rep = dict(rep, events=_merge_events(reps))
        if any((r.get("distress") or {}).get("detected") for r in reps):
            rep["distress"] = max(((r.get("distress") or {}) for r in reps), key=lambda d: d.get("score") or -1e9)
        dets = []
        prefs0 = self.prefs_fn()
        for e in rep.get("events") or []:
            if HA.SEVERITY_RANK.get(e.get("severity_prior"), 0) < HA.SEVERITY_RANK["low"]:
                continue                                   # "מידע" (סירנה) - לא מקפיץ חלון
            if e.get("category") == "gunshot" and not prefs0.get("gunshot_listen", False):
                continue                                   # ירי בהאזנה רציפה: רק אם הופעל בהגדרות (כבוי כברירת מחדל)
            dets.append({"category": e["category"], "severity": e["severity_prior"],
                         "confidence": float(e.get("detection_confidence") or 0.0), "label_he": e.get("label_he"),
                         "explanation": _explain(e),
                         "meta": {"score": e.get("score"), "threshold": e.get("threshold"), "model": e.get("model"),
                                  "model_version": rep.get("model_version"),
                                  "quality": (rep.get("quality") or {}).get("status"),
                                  "near_threshold": bool(e.get("near_threshold")),
                                  "area_lowered": bool(e.get("area_lowered"))}})
        d = rep.get("distress") or {}
        if d.get("detected"):
            dets.append({"category": "distress_voice", "severity": "medium",
                         "confidence": float(d.get("probability") or 0.0), "label_he": "קול מצוקה (צרחה / צעקה / בכי)",
                         "explanation": "צליל שדומה לצרחה, צעקה או בכי. צעקות שמחה ומשחק נשמעות דומה.",
                         "meta": {"score": d.get("score"), "model_version": rep.get("model_version"),
                                  "area_lowered": bool(d.get("area_lowered"))}})
        # האזנה רציפה = רק רמת "high" של מודל הסכנה הקולי (בבדיקת קיפולים: 95%+ מההתרעות אמיתיות, ולא יותר התראות
        # שווא לשעה מהמודל הקודם). רמת "check" (85% מהסכנות) רגישה מדי להאזנה רציפה (מאות שווא לשעה על רעשים קשים)
        # ומשמשת רק בהערכת סיכון.
        # מופעל רק אם המשתמש/ת הפעיל/ה את זה בהגדרות (danger_sound_listen, כבוי כברירת מחדל)
        listen = bool(prefs0.get("danger_sound_listen", False))
        if listen and prefs0.get("danger_sound_walk_only", False):
            # רק בזמן "ליווי הביתה": ברחוב רמת high כמעט לא טועה, ובבית/באירועים היא שואלת בטעות על צחוק, ספורט וילדים
            try:
                listen = bool(self.walking_fn())
            except Exception:  # noqa: BLE001 - unknown state: don't pop up (the risk assessment still runs)
                listen = False
        sds = [r.get("sound_danger") for r in reps if (r.get("sound_danger") or {}).get("level") == "high"] if listen else []
        if sds and prefs0.get("danger_sound_memory", True):
            # a sound this user already marked "false alarm" doesn't pop up again, unless it is clearly stronger
            kept = [s for s in sds if not self._remembered(s)]
            self.stats["remembered_false_alarm"] += len(sds) - len(kept)
            sds = kept
        if sds and not d.get("detected"):
            # צרחה או מכה מול רעש יומיומי דומה. גם הסף הזה יורד ככל שהאזור מסוכן יותר (sound_danger.threshold)
            sd = max(sds, key=lambda s: s.get("probability") or 0.0)
            area_txt = ""
            if sd.get("area_tier") in ("elevated", "high"):
                area_txt = f" באזור הזה (פשיעה פי {sd['area_ratio']:.1f} מהחציון) הרגישות מוגברת."
            dets.append({"category": "danger_sound", "severity": "medium",
                         "confidence": float(sd.get("probability") or 0.0), "label_he": "צליל סכנה (צרחה / מכה)",
                         "explanation": "צליל שדומה לצרחה או למכה. צחוק, קהל וספורט נשמעים לפעמים דומה." + area_txt,
                         "meta": {"model": sd.get("model"), "threshold": sd.get("high_threshold"),
                                  "area_ratio": sd.get("area_ratio"), "area_tier": sd.get("area_tier"),
                                  "model_version": rep.get("model_version"),
                                  # its threshold already dropped with the area: don't raise its severity again
                                  "area_lowered": bool(sd.get("area_tier") in ("elevated", "high"))},
                         "_fps": [(s.get("model"), s["fingerprint"]) for s in sds if s.get("fingerprint") is not None]})
        if not d.get("detected") and self._sequence_fired(now):
            k = self.sequence_rule["k"]
            dets.append({"category": "distress_voice", "severity": "medium", "confidence": self._seq_conf,
                         "label_he": "צעקות חוזרות",
                         "explanation": f"{k} קטעי קול דמויי צעקה בתוך שניות ספורות. צעקות שמחה ומשחק נשמעות דומה.",
                         "meta": {"rule": self.sequence_rule.get("version"), "model_version": rep.get("model_version")}})
        return self._emit(dets, reps, area, now, phrase)

    def _emit(self, dets, reps, area, now, phrase=None):
        """רישום למד הסכנה, ואז חלון / רישום בלבד לכל זיהוי."""
        out = []
        prefs = self.prefs_fn()
        self._note_sounds(dets, reps, prefs, now, phrase)
        for det in dets:
            det["phrase"] = phrase
            self.stats["detections"] += 1
            self._apply_area(det, area)
            kind, alert = self.manager.decide(det)
            if alert is None:
                continue                                    # שקט אחרי תגובה / הגבלת קצב - לא נרשם שוב
            self._keep_fps(alert, det.get("_fps"))
            show, why = True, None
            always = bool(det.get("always"))                # שיח אלים בחשבון של ילד/ה: לא תלוי בהעדפות החלונות
            if not always and not prefs.get("popups", True):
                show, why = False, "popups_disabled"
            elif not always and not HA.severity_allowed(alert["severity"], prefs):
                show, why = False, "below_min_severity"
            else:
                ok, reason = self.can_show()
                if not ok:
                    show, why = False, reason
            if kind in ("new", "update"):
                try:
                    HA.record_alert(self.username, alert, shown=show, reason_not_shown=why)
                except Exception:  # noqa: BLE001
                    pass
                if show:
                    self.on_alert(kind, alert)
            out.append((kind, alert, show, why))
        return out

    def _note_sounds(self, dets, reps, prefs, now, phrase=None):
        """What the danger meter counts: the detections above, plus the sound-danger model at "high" even when its
        popup is off. A sound kind and a time only, never loudness or audio."""
        found = {d["category"]: d for d in dets}
        if "danger_sound" not in found:
            sds = [r["sound_danger"] for r in reps if (r.get("sound_danger") or {}).get("level") == "high"]
            if prefs.get("danger_sound_memory", True):
                sds = [s for s in sds if not self._remembered(s)]
            if sds:
                found["danger_sound"] = {"severity": "medium", "label_he": "צליל סכנה (צרחה / מכה)"}
        # קול דמוי צרחה: האם שני המודלים מסכימים (sound_confirm). לא מאומת = המד מחכה לעוד בסיס
        agreed = any((r.get("sound_danger") or {}).get("level") == "high" and r["sound_danger"].get("confirmed")
                     for r in reps)
        # ציון המודל נשמר ליד תשובת המשתמש/ת, אם נשאלה (sound_answers)
        scores = [r["sound_danger"]["score"] for r in reps if (r.get("sound_danger") or {}).get("score") is not None]
        new = [{"ts": now, "until": now, "phrase": phrase, "category": c, "severity": d["severity"], "label_he": d.get("label_he"),
                "score": round(float(max(scores)), 3) if scores and c in VOICE_LIKE else None,
                "confirmed": agreed or c not in VOICE_LIKE} for c, d in found.items()]
        same = {s["category"]: s for s in self._sounds if phrase is not None and s.get("phrase") == phrase}
        changed = False
        for n in list(new):                      # המשך של אותו מקטע: אותו צליל, לא חזרה
            s = same.get(n["category"])
            if s:
                changed = changed or (n["confirmed"] and not s["confirmed"])
                s.update(until=now, confirmed=s["confirmed"] or n["confirmed"],
                         severity=max(s["severity"], n["severity"], key=lambda v: HA.SEVERITY_RANK.get(v, 0)),
                         score=max((v for v in (s["score"], n["score"]) if v is not None), default=None))
                new.remove(n)
        self._sounds = [s for s in self._sounds if now - s["ts"] <= 600][-200:] + new
        if new or changed:
            self.on_sounds()

    def shouted(self, now=None, within=8.0):
        """האם מודל הקול שמע ממש עכשיו צעקה או צרחה (danger_speech: שיח בצעקות)."""
        now = time.time() if now is None else now
        return any(s["category"] in VOICE_LIKE and now - s.get("until", s["ts"]) <= within for s in list(self._sounds))

    def recent_sounds(self):
        return list(self._sounds)

    def forget_unclear(self, until):
        """"הכול בסדר": המד שוכח קולות לא ברורים שנשמעו עד השאלה. צליל מאומת או חדש יותר נשאר."""
        self._sounds = [s for s in self._sounds
                        if s["ts"] > until or s["category"] not in VOICE_LIKE or s.get("confirmed", True)]

    def _area(self):
        try:
            return self.area_fn()
        except Exception:  # noqa: BLE001 - כשל במיקום/בנתוני אזור = סף רגיל, לא השבתת הזיהוי
            return None

    @staticmethod
    def _apply_area(det, area):
        """רמת הסכנה = הצליל ואז האזור. ברשומה נשמרת רק הרמה - בלי שם אזור ובלי מיקום."""
        if not area or not area.get("known"):
            return
        meta = det["meta"]
        sound = det["severity"]
        det["severity"] = area_risk.danger_level(sound, area, meta.get("area_lowered"))
        meta.update(sound_severity=sound, area_level=area["level"])
        if meta.get("area_lowered") or det["severity"] != sound:
            det["explanation"] = f"{det['explanation'].rstrip('.')}. {area_risk.NOTE_HE}."

    def _note_soft(self, rep, ts):
        rule = self.sequence_rule
        if not rule:
            return
        d = (rep.get("distress") or {}).get("score")
        s = (rep.get("category_scores") or {}).get("scream")
        hit = (d is not None and d >= rule["t_low"]) or (s is not None and s >= rule["s_low"])
        prob = float((rep.get("distress") or {}).get("probability") or 0.0)
        self._soft.append((ts, bool(hit), prob))
        self._soft = [e for e in self._soft if ts - e[0] <= rule["span_s"] * 2][-6:]

    def _sequence_fired(self, now):
        rule = self.sequence_rule
        if not rule:
            return False
        hits = [e for e in self._soft if e[1] and now - e[0] <= rule["span_s"] * 2]
        if len(hits) < rule["k"]:
            return False
        self._seq_conf = float(sorted(h[2] for h in hits)[len(hits) // 2])
        self._soft = []                          # אותו רצף לא נספר פעמיים
        return True

    def status(self, listener_active):
        if not listener_active:
            return "הזיהוי ברקע לא פעיל: הוא עובד רק כשההאזנה הקולית למילות הקוד פועלת"
        return "הזיהוי ברקע פעיל (מקומי, בלי שמירת אודיו)"


def _merge_events(reps):
    best = {}
    for r in reps:
        for e in r.get("events") or []:
            if e["category"] not in best or (e.get("margin") or 0) > (best[e["category"]].get("margin") or 0):
                best[e["category"]] = e
    return list(best.values())


def _explain(e):
    base = {"gunshot": "צליל שדומה לירי", "explosion": "צליל שדומה לפיצוץ", "glass_break": "צליל של שבירת זכוכית",
            "alarm": "צליל של אזעקה", "scream": "צליל שדומה לצרחה", "impact": "חבטה חזקה",
            "fireworks": "צליל שדומה לזיקוקים", "siren": "סירנה"}.get(e["category"], e.get("label_he") or "")
    note = {"gunshot": "זיקוקים ותופים יכולים להישמע דומה", "explosion": "זיקוקים ורעם יכולים להישמע דומה",
            "alarm": "צופר רכב לפעמים מזוהה כאזעקה", "scream": "צעקות שמחה ומשחק נשמעות דומה"}.get(e["category"])
    near = " (קרוב לסף - לא ודאי)" if e.get("near_threshold") else ""
    return base + near + (f". {note}" if note else "")
