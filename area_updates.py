# -*- coding: utf-8 -*-
"""
area_updates.py - עדכון רמת הסיכון של מקום לפי מה שהמשתמש/ת אישר/ה שקרה שם.

נתוני המשטרה מתעדכנים לאט. כשמישהו מאשר שהמקום מסוכן (דירוג "לא בטוח כאן", אישור התראת צליל, או אירוע SOS שדורג
כאמיתי), הרמה של המקום עולה מיד, גם בביקור הבא, ויורדת בהדרגה עם הזמן.

כללים (מדיניות, לא מספרים שנלמדו: אין עדיין דיווחים אמיתיים ללמוד מהם):
- **רק אישור של אדם נשמר.** צליל לבדו משפיע על המד לכמה דקות (danger_meter) ולא על המקום. אחרת נוצר מעגל: צליל ->
  אזור מסוכן יותר -> סף נמוך יותר -> עוד צלילים.
- העדכון רק מעלה. הוא לעולם לא מוריד מתחת לנתון הרשמי, ו"בטוח כאן" רק מוחק דיווחים קודמים של אותו משתמש באותו מקום.
- דיווח חוזר על אותו מקום בתוך יממה נספר פעם אחת (החזק מביניהם).
- בטווח 300 מ' בלבד, ולא על כל האזור הסטטיסטי. מקום שאין עליו נתונים יכול להפוך ל"ידוע" רק בכיוון של סיכון.
- לכל משתמש/ת בנפרד. מוצפן במחשב (storage.protect_text), לא נשלח. המיקום מעוגל ל-~100 מ'. עד 200 דיווחים, חצי שנה.
"""
import json
import math
import threading
import time

import area_risk

KEY = "area_updates"
WEIGHT = {"rated_unsafe": 1.0, "sound_confirmed": 1.5, "event_confirmed": 2.0}
HALF_LIFE_DAYS = 30.0
MAX_AGE_DAYS = 180
MAX_ITEMS = 200
RADIUS_M = 300
SAME_PLACE_M = 150
SAME_DAY_S = 86400
# משקל מצטבר -> רצפה ליחס האזור (area_risk: 1.5 = מוגבר, 2 = גבוה)
FLOORS = ((2.0, 2.0), (0.5, 1.5))
_LOCK = threading.Lock()


def _dist(a, b, c, d):
    y = (c - a) * 111_320.0
    x = (d - b) * 111_320.0 * math.cos(math.radians((a + c) / 2))
    return math.hypot(x, y)


def _load(username):
    import incident_store
    import storage
    try:
        raw = incident_store.get_setting(username, KEY)
        items = json.loads(storage.unprotect_text(raw)) if raw else []
        return [i for i in items if {"ts", "lat", "lon", "w"} <= set(i)]
    except Exception:  # noqa: BLE001 - לא קריא = אין עדכונים, הנתון הרשמי נשאר
        return []


def _save(username, items):
    import incident_store
    import storage
    incident_store.set_setting(username, KEY, storage.protect_text(json.dumps(items)))


def record(username, location, kind, now=None):
    """שומר אישור של המשתמש/ת. מחזיר False כשאין מיקום מדויק או כשהרגישות לפי אזור כבויה."""
    now = time.time() if now is None else now
    if not username or kind not in WEIGHT or not area_risk.enabled(username) \
            or not area_risk.usable_location(location, now):
        return False
    lat, lon, w = round(float(location["lat"]), 3), round(float(location["lon"]), 3), WEIGHT[kind]
    with _LOCK:
        items = [i for i in _load(username) if now - i["ts"] <= MAX_AGE_DAYS * 86400]
        same = [i for i in items if now - i["ts"] < SAME_DAY_S and _dist(lat, lon, i["lat"], i["lon"]) <= SAME_PLACE_M]
        if same:
            same[-1]["w"] = max(same[-1]["w"], w)
        else:
            items.append({"ts": now, "lat": lat, "lon": lon, "w": w})
        _save(username, items[-MAX_ITEMS:])
    return True


def forget_here(username, location, now=None):
    """"בטוח כאן": מוחק את הדיווחים של המשתמש/ת במקום הזה. הנתון הרשמי לא משתנה."""
    if not username or not area_risk.usable_location(location, now):
        return 0
    lat, lon = float(location["lat"]), float(location["lon"])
    with _LOCK:
        items = _load(username)
        keep = [i for i in items if _dist(lat, lon, i["lat"], i["lon"]) > RADIUS_M]
        if len(keep) != len(items):
            _save(username, keep)
    return len(items) - len(keep)


def clear(username):
    with _LOCK:
        _save(username, [])


def count(username):
    return len(_load(username))


def weight_at(username, location, now=None):
    now = time.time() if now is None else now
    lat, lon = float(location["lat"]), float(location["lon"])
    # max(0, ...): שעון שזז אחורה לא מעלים דיווח טרי
    return sum(i["w"] * 0.5 ** (max(0.0, now - i["ts"]) / 86400 / HALF_LIFE_DAYS) for i in _load(username)
               if now - i["ts"] <= MAX_AGE_DAYS * 86400 and _dist(lat, lon, i["lat"], i["lon"]) <= RADIUS_M)


def apply(area, username, location, now=None):
    """area = area_risk.lookup(...). -> אותו מבנה, עם יחס גבוה יותר ו-reported=True אם יש דיווחים קרובים."""
    if not username or not area_risk.usable_location(location, now) or not area_risk.enabled(username):
        return area
    w = weight_at(username, location, now)
    floor = next((f for lim, f in FLOORS if w >= lim), None)
    if floor is None or (area["known"] and area["ratio"] >= floor):
        return area
    return {"known": True, "ratio": floor, "level": area_risk.level_for(floor),
            "sensitivity": area_risk.sensitivity_for(floor), "reported": True}
