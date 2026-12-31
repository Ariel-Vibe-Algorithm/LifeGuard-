# -*- coding: utf-8 -*-
"""
hazard_no_answer.py - התראת סכנה שאין עליה תשובה במשך דקה -> SOS (החלטת בעל המוצר, 31.12.2026: "לפעמים אין מקום לאשר
את הסכנה"). עד אז חלון ההתראה רק הציע, ומי שלא יכול/ה לגשת למחשב נשאר/ה בלי עזרה.

- הטיימר נדרך רק כשהחלון באמת הוצג (hazard_alert_ui קורא ל-arm). בלי שאלה על המסך "אין תשובה" לא אומר כלום.
- כל תגובה בחלון עוצרת אותו: סגירה, התראת שווא, מקום בטוח, הודעה לאנשי קשר, חיוג, SOS. גם כל אירוע חירום אחר.
- רק סוגים שמעידים על סכנה לאדם (KINDS). זיקוקים, אזעקות, חבטה ושבירת זכוכית - חלון בלבד: צלחת שנשברת נשמעת אותו דבר
  (2.6 זיהויים שגויים לשעה בבית, research/hazard_v2_benchmark.md).
- השרת מקבל זיהוי *לא מאושר* (ביטחון MAX_CONFIDENCE < 0.7, server/privacy.activation_for): אנשי הקשר מקבלים SOS מלא,
  מתנדבים זרים רק אחרי "זה אמיתי" במסך ה-SOS (engine.confirm_active_sos). סיבה: צליל לבדו טועה - בבדיקה על ESC-50 נפתח
  חלון ב-10 מ-11 הקלטות של תינוק בוכה וב-8 מ-10 של זיקוקים.
- שיח אלים: SOS בלי סירנה ובלי אזהרה קולית, כי מי שמאיים כנראה בחדר.
- מחשב שהתעורר משינה אחרי שהדקה עברה: מתחילים דקה חדשה, לא שולחים SOS על משהו ישן.
"""
import threading
import time

import hazard_alerts as HA
import wellness_check as W

SECONDS = 60
LATE_S = 20
MAX_CONFIDENCE = 0.65
SOURCE = "hazard_no_answer"
KINDS = ("gunshot", "explosion", "scream", "distress_voice", "danger_sound", "violent_speech")


def applies(alert, username, prefs=None):
    if alert.get("category") not in KINDS or alert.get("response") is not None:
        return False
    prefs = prefs or HA.load_prefs(username)
    if prefs.get("auto_sos", True):
        return True
    if alert["category"] != "violent_speech":
        return False
    import danger_speech
    return danger_speech.is_child(username)          # אצל ילד/ה זיהוי שיח אלים קבוע, וגם מה שבא אחריו


def risk(alert):
    """-> (server_trigger, risk) כמו "הכל בסדר?" בלי תשובה, אבל צליל לבדו נשאר "לא מאושר"."""
    trigger, r = W.wellness_risk("danger_sound", float(alert.get("confidence") or 0.0), "no_answer")
    r["reasons"] = [f"זוהה: {alert.get('label_he') or alert['category']} (זיהוי אוטומטי שלא אומת)",
                    "לא הייתה תשובה להתראה במשך דקה"]
    c = r["confidence"]
    c["value"] = min(c["value"], MAX_CONFIDENCE)
    c["label"], c["explanation"] = "בינוני", r["reasons"]
    return trigger, r


class NoAnswer:
    def __init__(self, engine, seconds=SECONDS, clock=time.time):
        self.engine, self.seconds, self.clock = engine, seconds, clock
        self._items = {}                 # alert id -> (alert, deadline, timer)
        self._lock = threading.Lock()

    def arm(self, alert, prefs=None):
        """החלון מוצג עכשיו. קריאה חוזרת על אותה התראה לא מאריכה את הדקה."""
        if alert.get("attended") or not applies(alert, self.engine.username, prefs):
            return False
        with self._lock:
            if alert["id"] not in self._items:
                self._start(alert)
        return True

    def _start(self, alert):
        t = threading.Timer(self.seconds, self._expire, args=(alert["id"],))
        t.daemon = True
        self._items[alert["id"]] = (alert, self.clock() + self.seconds, t)
        t.start()

    def deadline(self, alert):
        with self._lock:
            item = self._items.get(alert["id"])
        return item[1] if item else None

    def answered(self, alert):
        """המשתמש/ת הגיב/ה: הטיימר נעצר ולא נדרך שוב על ההתראה הזאת."""
        alert["attended"] = True
        self._drop([alert["id"]])

    def cancel_all(self):
        with self._lock:
            ids = list(self._items)
        self._drop(ids)

    def _drop(self, ids):
        with self._lock:
            for i in ids:
                item = self._items.pop(i, None)
                if item:
                    item[2].cancel()

    def _expire(self, alert_id):
        with self._lock:
            item = self._items.pop(alert_id, None)
            if item is None or item[0].get("attended") or item[0].get("response") is not None:
                return
            alert, deadline, _t = item
            if self.clock() - deadline > LATE_S:
                self._start(alert)
                return
        self.engine.escalate_from_hazard(alert)
