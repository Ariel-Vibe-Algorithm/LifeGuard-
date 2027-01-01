# -*- coding: utf-8 -*-
"""
danger_speech.py - זיהוי שיח אלים: איומים, תחינות וקללות בכמה שפות, בצעקות או חוזר על עצמו.

הכלל (מדיניות, לא מודל שנלמד מנתונים): **מילה אחת לא מתריעה.** מתריעים רק על שיח, בתוך WINDOW_S שניות:
- איום מפורש ("אהרוג אותך") שנאמר בקול חזק.
- איום מפורש שחוזר בשני משפטים, גם בשקט.
- תחינה ("אל תיגע בי") בקול חזק, ועוד משפט עם תחינה, איום או קללה.
- שלוש קללות / השפלות שונות ומעלה ביותר ממשפט אחד, כשלפחות שניים מהמשפטים בקול חזק.
קללה בודדת, קללות בשקט, או צעקות בלי מילים כאלה - לא מתריעים.

- "קול חזק" = יחסית לדיבור הרגיל שנשמע במיקרופון הזה (LOUD_OVER_USUAL_DB), לא מספר קבוע לכולם. עוצמה לבדה לא מתריעה.
- המילים: content/danger_speech.json. נשמעות רק שפות שיש להן מודל תמלול במחשב; heard_languages() אומר אילו. עברית,
  אנגלית ורוסית - מודל לכל שפה; ערבית, אוקראינית, צרפתית וספרדית - מודל רב-לשוני אחד (speech_local.MULTI), פחות מדויק,
  שרץ רק כשנשמע קול חזק או שהשיח כבר התחיל, ורק כשהמודלים האחרים לא שמעו כלום מהמילון. הכול במחשב: שום קול או טקסט לא יוצא, לא נשמר ולא נרשם - רק סוג ההתראה וכמה פעמים.
- התוצאה היא חלון ששואל (hazard_monitor.report_speech), ורק אם לא ענו לו דקה - SOS (hazard_no_answer). בדיחה, סרט או משחק יכולים להישמע אותו דבר.
- מי מחליט: מבוגר/ת מכבה או מפעיל/ה בפרופיל (ברירת מחדל: פעיל). בחשבון ילד/ה עם קישור הורה מאושר זה תמיד פעיל.
"""
import collections
import functools
import json
import queue
import threading
import time

import numpy as np

import config
import speech_local as SL

WINDOW_S = 60
LOUD_OVER_USUAL_DB = 8.0
LOUD_ABSOLUTE_DB = -18.0          # עד שיש מספיק משפטים כדי לדעת מה רגיל במיקרופון הזה
USUAL_MIN_PHRASES = 5
ABUSE_MIN = 3
KINDS = ("threat", "plea", "abuse")
KIND_HE = {"threat": "איום מפורש", "plea": "תחינה בקול חזק", "abuse": "קללות והשפלות בצעקות"}
_KEY, _CHILD_KEY = "danger_speech", "danger_speech_child"
_SCRIPTS = (("he", "֐", "׿"), ("ar", "؀", "ۿ"), ("ru", "Ѐ", "ӿ"), ("am", "ሀ", "፿"))
_ONE_WORD_PREFIXES = "והש"
_WHOM = {"אותי", "אותכ", "לי", "לכ", "בי", "בכ", "ממני", "ממכ"}      # אחרי normalize_tokens


# ------------------------------------------------------------------ מילון
@functools.lru_cache(maxsize=1)
def lexicon():
    with open(config.resource_path("content", "danger_speech.json"), encoding="utf-8") as fh:
        return json.load(fh)["languages"]


@functools.lru_cache(maxsize=1)
def _entries():
    """שפה -> סוג -> [(ביטוי, המילים המנורמלות)]"""
    return {lang: {kind: [(p, SL.normalize_tokens(p)) for p in d[kind]] for kind in KINDS} for lang, d in lexicon().items()}


def text_language(text):
    """לפי הכתב. למודלים של עברית / אנגלית / רוסית זה מספיק; המודל הרב-לשוני אומר בעצמו מה השפה."""
    for ch in text or "":
        for lang, lo, hi in _SCRIPTS:
            if lo <= ch <= hi:
                return lang
        if ch.isascii() and ch.isalpha():
            return "en"
    return None


_SAME_SOUND = str.maketrans("חקטצ", "ככתס", "אהעוי")
SOUND_MIN_LETTERS = 6


def _sound(tokens):
    """עברית: איך זה נשמע ולא איך זה כתוב. התמלול כותב "ארצחותך" או "אך נוק אותך"."""
    s = "".join(tokens)
    return ("א" if s[:1] in "אהע" else s[:1]) + s[1:].translate(_SAME_SOUND)


@functools.lru_cache(maxsize=1)
def _threat_sounds():
    """רק לאיומים של כמה מילים, ורק התאמה מלאה: שגיאה של אות אחת כבר הופכת "אחבק אותך" ל"אחנוק אותך"."""
    out = {}
    for p, w in _entries()["he"]["threat"]:
        if len(w) > 1 and len(_sound(w)) >= SOUND_MIN_LETTERS:
            out[_sound(w)] = p
    return out


_AR_SOUND = str.maketrans("أإآىةطصضظذثقؤئ", "ااايهتسدزدتكوي")
AR_MISTAKES, AR_MIN_LETTERS = 0.2, 8


def _ar_sound(tokens):
    return "".join(tokens).translate(_AR_SOUND)


def _inside(want, heard):
    """כמה אותיות צריך לתקן כדי למצוא את want בתוך heard."""
    prev = [0] * (len(heard) + 1)
    for i, a in enumerate(want, 1):
        cur = [i]
        for j, b in enumerate(heard, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (a != b)))
        prev = cur
    return min(prev)


def _ar_similar(tokens, kind):
    """
    התמלול בערבית שוגה בערך בכל אות רביעית ומחבר מילים, ולכן ביטויים של כמה מילים מושווים לפי צליל, ובביטוי של 8 אותיות
    ומעלה מותרת שגיאה בחמישית מהן. נמדד על 28 הקלטות: כך נתפסים 47% מהביטויים באורך הזה (מדויק: פחות מ-16%), והתאמה שגויה
    אחת ב-1,275 משפטים רגילים. בסף של רבע: 60%, אבל 22 התאמות שגויות.
    """
    heard = _ar_sound(tokens)
    out = set()
    for p, w in _entries()["ar"][kind]:
        s = _ar_sound(w)
        if len(w) > 1 and _inside(s, heard) <= (int(len(s) * AR_MISTAKES) if len(s) >= AR_MIN_LETTERS else 0):
            out.add(p)
    return out


def find(text, lang=None):
    """-> {"threat": [...], "plea": [...], "abuse": [...]}: ביטויים מהמילון שנאמרו. מילה בודדת - רק התאמה מדויקת."""
    lang = lang or text_language(text)
    out = {k: [] for k in KINDS}
    if lang not in lexicon():
        return out
    tokens = SL.normalize_tokens(text)
    words = set(tokens)
    if lang == "he":
        words |= {t[1:] for t in tokens if len(t) > 3 and t[0] in _ONE_WORD_PREFIXES}
    for kind in KINDS:
        hits = {p for p, want in _entries()[lang][kind]
                if (want[0] in words if len(want) == 1 else SL.tokens_contain(tokens, want, allow_prefixes=True))}
        if lang == "he":                         # "לעזוב את" הוא לא "עזוב אותי": על מי מדברים - רק התאמה מדויקת
            hits = {p for p, want in _entries()[lang][kind] if p in hits and all(w in words for w in want if w in _WHOM)}
        if kind == "threat" and lang == "he":
            hits |= {_threat_sounds()[s] for i in range(len(tokens)) for n in (1, 2, 3, 4)
                     for s in [_sound(tokens[i:i + n])] if s in _threat_sounds()}
        if lang == "ar":
            hits |= _ar_similar(tokens, kind)
        out[kind] = sorted(p for p in hits if not any(p != o and p in o for o in hits))
    return out


def heard_languages():
    own = [c for c in SL.CATALOG if SL.is_available(c)]
    multi = [c for c in SL.MULTI_LANGUAGES if c not in own] if SL.is_available(SL.MULTI) else []
    return [c for c in own + multi if c in lexicon()]


# ------------------------------------------------------------------ מי מחליט
def is_child(username, now=None):
    try:
        import incident_store
        until = float(incident_store.get_setting(username, _CHILD_KEY, "0") or 0)
    except Exception:  # noqa: BLE001
        return False
    return until > (time.time() if now is None else now)


def update_child(username, response, now=None):
    """תשובת השרת על קישורי הורה-ילד/ה -> האם זה חשבון של ילד/ה. נשמר במחשב, ולכן נשאר גם בלי חיבור.
    השרת קובע (child_lock_until); בשרת ישן - לפי קישור פעיל."""
    import incident_store
    now = time.time() if now is None else now
    if "child_lock_until" in response:
        until = float(response["child_lock_until"] or 0)
    else:
        until = max([_adult_at(g, now) for g in response.get("links") or []
                     if g.get("my_role") == "child" and g.get("status") == "active"], default=0)
    incident_store.set_setting(username, _CHILD_KEY, str(until))
    return until > now


def _adult_at(link, now):
    age = link.get("child_age")
    if age is None:
        return now + 365 * 86400                 # הגיל לא נמסר: כל עוד הקישור פעיל (מתעדכן בכל חיבור)
    return float(link.get("created_at") or now) + (18 - int(age)) * 365.25 * 86400


def enabled(username):
    if is_child(username):
        return True
    try:
        import incident_store
        return incident_store.get_setting(username, _KEY, "on") != "off"
    except Exception:  # noqa: BLE001
        return False


def set_enabled(username, on):
    """-> האם פעיל עכשיו. בחשבון ילד/ה אי אפשר לכבות."""
    if is_child(username):
        return True
    import incident_store
    incident_store.set_setting(username, _KEY, "on" if on else "off")
    return bool(on)


# ------------------------------------------------------------------ עוצמה
def level_db(samples, rate=SL.SAMPLE_RATE):
    """העוצמה של החלק החזק במשפט (אחוזון 90 של קטעי 0.1 ש'), dBFS."""
    n = rate // 10
    x = np.asarray(samples, np.float32)
    x = x[:len(x) // n * n].reshape(-1, n) if len(x) >= n else x.reshape(1, -1)
    if x.size == 0:
        return -120.0
    return float(20 * np.log10(max(1e-6, np.percentile(np.sqrt((x.astype(np.float64) ** 2).mean(axis=1)), 90))))


class Loudness:
    """מה רגיל במיקרופון הזה: הרבעון התחתון של המשפטים האחרונים, כדי שגם באמצע ריב הצעקות לא יהפכו ל"רגיל"."""

    def __init__(self):
        self.recent = collections.deque(maxlen=60)

    def loud(self, db):
        usual = float(np.percentile(self.recent, 25)) if len(self.recent) >= USUAL_MIN_PHRASES else None
        self.recent.append(db)
        return db >= LOUD_ABSOLUTE_DB if usual is None else db >= usual + LOUD_OVER_USUAL_DB


# ------------------------------------------------------------------ ההחלטה
class Rule:
    """משפט אחר משפט -> סוג ההתראה או None. בזיכרון בלבד: זמן, חזק או לא, ואילו ביטויים."""

    def __init__(self):
        self.items = []

    def active(self, now):
        return any(now - i["ts"] <= WINDOW_S for i in self.items)

    def add(self, hits, loud, now):
        self.items = [i for i in self.items if now - i["ts"] <= WINDOW_S]
        if not any(hits[k] for k in KINDS):
            return None
        self.items.append({"ts": now, "loud": bool(loud), **{k: set(hits[k]) for k in KINDS}})
        its = self.items
        threats = [i for i in its if i["threat"]]
        pleas = [i for i in its if i["plea"]]
        abuse = [i for i in its if i["abuse"]]
        kind = None
        if any(i["loud"] for i in threats) or len(threats) >= 2:
            kind = "threat"
        elif any(i["loud"] for i in pleas) and len(its) >= 2:
            kind = "plea"
        elif len(abuse) >= 2 and sum(i["loud"] for i in abuse) >= 2 and len(set().union(*(i["abuse"] for i in abuse))) \
                >= ABUSE_MIN:
            kind = "abuse"
        if kind:
            self.items = []                      # אותו שיח לא מתריע פעמיים על אותם משפטים
            return {"kind": kind, "phrases": len(its), "loud_phrases": sum(i["loud"] for i in its)}
        return None


def detection(found, child):
    """-> זיהוי בפורמט של hazard_monitor. בלי המילים עצמן."""
    return {"category": "violent_speech", "severity": "medium",
            "confidence": 0.0, "label_he": "שיח אלים או מאיים", "always": bool(child),
            "explanation": f"{KIND_HE[found['kind']]}. בדיחה, סרט או משחק נשמעים לפעמים אותו דבר.",
            "meta": {"rule": "danger_speech_v1", "area_lowered": True, **found}}   # האזור לא משנה את החומרה


class Monitor:
    """מקבל את התמלול מהמאזין הקולי, מתהליכון נפרד: תמלול לשפות נוספות לא מעכב את מילות הקוד."""

    def __init__(self, username, report, shouted=None, transcribe=None, transcribe_multi=None):
        self.username, self.report = username, report
        self.shouted = shouted or (lambda: False)   # מודל הקול שמע צעקה בשניות האחרונות
        self._transcribe = transcribe or SL.transcribe
        self._multi = transcribe_multi or SL.transcribe_multi
        self.loudness, self.rule = Loudness(), Rule()
        self._q = queue.Queue(maxsize=3)
        self._thread = None

    def feed(self, texts, audio):
        """לא חוסם. עמוס - המשפט מדולג."""
        if not enabled(self.username):
            return
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, name="LifeGuard-DangerSpeech", daemon=True)
            self._thread.start()
        try:
            self._q.put_nowait((list(texts), audio))
        except queue.Full:
            pass

    def _loop(self):
        SL.preload([SL.MULTI])                   # ברקע: שהצעקה הראשונה לא תחכה לטעינה
        while True:
            try:
                texts, audio = self._q.get(timeout=30)
            except queue.Empty:
                return
            try:
                self.process(texts, audio)
            except Exception:  # noqa: BLE001 - משפט אחד שנכשל לא עוצר את הזיהוי
                pass

    def process(self, texts, audio, now=None):
        now = time.time() if now is None else now
        x, sr = SL.audio_data_to_float(audio)
        loud = self.loudness.loud(level_db(x, sr)) or bool(self.shouted())
        texts = list(texts)
        reason = loud or self.rule.active(now)
        if reason:                               # שפות נוספות עולות זמן מעבד: רק כשיש סיבה
            have = {text_language(t) for t in texts}
            texts += [t for t in (self._transcribe(x, sr, c) for c in heard_languages()
                                  if c not in have and c in SL.CATALOG) if t]
        hits = {k: set() for k in KINDS}
        for t in texts:
            for k, v in find(t).items():
                hits[k] |= set(v)
        if reason and not any(hits.values()):
            text, lang = self._multi(x, sr)
            if lang:
                hits = {k: set(v) for k, v in find(text, lang).items()}
        found = self.rule.add(hits, loud, now)
        if found:
            self.report(detection(found, is_child(self.username, now)))
        return found
