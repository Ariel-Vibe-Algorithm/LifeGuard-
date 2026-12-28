# -*- coding: utf-8 -*-
"""
sound_answers.py - "שמענו משהו. הכול בסדר?": התשובות של המשתמש/ת לצליל לא ברור, כדי שיהיו דוגמאות אמיתיות מהשטח.

נשמר: מועד, התשובה, סוג הצליל, ציון המודל ורמת האזור. **בלי הקלטה, בלי טביעת אצבע של הקול ובלי מיקום.** מוצפן במחשב,
לא נשלח לשום מקום. עד 300 תשובות, שנה.
"הכול בסדר" לא אומר שהצליל לא היה צרחה (אולי של מישהו אחר), ולכן הוא לא נכנס ל-false_alarm_memory ולא משנה סף.
"""
import json
import threading
import time

KEY = "sound_answers"
MAX_ITEMS = 300
MAX_AGE_DAYS = 365
ASK_EVERY_S = 600              # אחרי תשובה: לא שואלים שוב 10 דקות
_LOCK = threading.Lock()


def load(username):
    import incident_store
    import storage
    try:
        raw = incident_store.get_setting(username, KEY)
        return [i for i in (json.loads(storage.unprotect_text(raw)) if raw else []) if {"ts", "ok"} <= set(i)]
    except Exception:  # noqa: BLE001 - לא קריא = אין תשובות
        return []


def _save(username, items):
    import incident_store
    import storage
    incident_store.set_setting(username, KEY, storage.protect_text(json.dumps(items)))


def add(username, ok, sound, area_level=None, now=None):
    now = time.time() if now is None else now
    with _LOCK:
        items = [i for i in load(username) if now - i["ts"] <= MAX_AGE_DAYS * 86400]
        items.append({"ts": int(now), "ok": bool(ok), "category": sound.get("category"), "score": sound.get("score"),
                      "area": area_level})
        _save(username, items[-MAX_ITEMS:])


def clear(username):
    with _LOCK:
        _save(username, [])
