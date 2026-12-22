# -*- coding: utf-8 -*-
"""
danger_meter.py - רמת הסכנה סביב המשתמש/ת עכשיו, לתצוגה במסך הבית.

שלושה מקורות:
- **המקום**: פשיעה באזור ביחס לחציון העיר (area_risk), לילה ורחוב בלי תאורה (context_risk). מעלים.
- **מקום בטוח קרוב**: תחנת משטרה, תחנת כיבוי או בית חולים עם מיון (הרשימה המובנית, בלי אינטרנט). מוריד.
- **צלילי סכנה** שמודלי הקול זיהו ב-10 הדקות האחרונות (hazard_monitor). מעלים.

כללים:
- **עוצמת קול היא לא קלט.** אין כאן מד רעש ואין RMS: רק סוג הצליל שהמודל זיהה. דיבור חזק לא מעלה את הרמה.
- צליל של קול אנושי (צרחה, קול מצוקה) דומה לפעמים לצחוק ולשמחה, ולכן פעם אחת נספרת חלש, ורק חזרה נספרת מלא.
- מקום בטוח מוריד רק את חלק המקום. צרחה ליד תחנת משטרה היא עדיין צרחה.
- אין מיקום מדויק או אין נתונים על האזור -> "לא ידוע". לעולם לא "בטוח".
- תצוגה בלבד: לא מתריע, לא מפעיל SOS ולא משנה את רגישות הזיהוי. המיקום לא נשמר ולא נשלח מכאן.
הניקוד הוא מדיניות, לא מספר שנלמד מנתונים.
"""
import time

import area_risk

_KEY = "danger_meter"

SAFE_NEAR_M = 150             # קו אווירי
SAFE_CLOSE_M = 400
SAFE_TYPES = ("police", "fire_station", "hospital")

SOUND_FULL_S = 120            # צליל נספר במלואו 2 דקות
SOUND_FADE_S = 600            # ואז חלש יותר, עד 10 דקות
REPEAT_S = 60                 # שני זיהויים של קול אנושי בתוך דקה = חזרה
REPEAT_MIN_GAP_S = 2.0        # אותו צליל שנחתך לשני מקטעים צמודים הוא לא חזרה
VOICE_KINDS = ("distress_voice", "scream", "danger_sound")
SOUND_POINTS = {"high": 3, "medium": 2, "low": 1}

LEVEL_MEDIUM = 2
LEVEL_HIGH = 3
LEVEL_HE = {"low": "נמוכה", "medium": "בינונית", "high": "גבוהה", "unknown": "לא ידועה"}
SOUND_HE = {"distress_voice": "קול מצוקה", "scream": "צרחה", "danger_sound": "צרחה או מכה"}


def enabled(username):
    """מצב שמפעילים בלחיצה במסך הבית (כבוי כברירת מחדל: הוא משתמש במיקום באופן קבוע)."""
    try:
        import incident_store
        return incident_store.get_setting(username, _KEY, None) == "on"
    except Exception:  # noqa: BLE001
        return False


def set_enabled(username, on):
    import incident_store
    incident_store.set_setting(username, _KEY, "on" if on else "off")


def nearest_safe_place(location, places=None):
    """-> {"name", "type_label", "distance_m"} עד SAFE_CLOSE_M, או None. בלי רשת."""
    import map_module
    lat, lon = float(location["lat"]), float(location["lon"])
    best = None
    for p in (map_module._bundled_places() if places is None else places):
        if p["type"] not in SAFE_TYPES or not map_module._usable(p):
            continue
        if abs(p["lat"] - lat) > 0.01 or abs(p["lon"] - lon) > 0.01:
            continue
        d = map_module._haversine_m(lat, lon, p["lat"], p["lon"])
        if d <= SAFE_CLOSE_M and (best is None or d < best["distance_m"]):
            best = {"name": p.get("name"), "type_label": p["type_label"], "distance_m": d}
    return best


def sound_points(sounds, now):
    """sounds: [{"ts", "category", "severity", "label_he"}] -> (ניקוד, הצליל החזק או None). המרבי, לא סכום."""
    best, top = 0, None
    voices = [s["ts"] for s in sounds if s["category"] in VOICE_KINDS]
    for s in sounds:
        age = now - s["ts"]
        if age < 0 or age > SOUND_FADE_S:
            continue
        pts = SOUND_POINTS.get(s["severity"], 0)
        if s["category"] in VOICE_KINDS and not any(
                REPEAT_MIN_GAP_S <= abs(t - s["ts"]) <= REPEAT_S for t in voices):
            pts = min(pts, 1)
        if age > SOUND_FULL_S:
            pts = max(0, pts - 1)
        if pts and (pts > best or (pts == best and s["ts"] > top["ts"])):
            best, top = pts, s
    return best, top


def assess(location, sounds=(), now=None, listening=False, places=None):
    """-> {"level", "level_he", "score", "up": [...], "down": [...], "notes": [...]}. טקסטים בעברית לתצוגה."""
    import context_risk
    now = time.time() if now is None else now
    up, down, notes = [], [], []
    place, area, safe = 0, dict(area_risk.UNKNOWN), None
    precise = area_risk.usable_location(location, now)
    if precise:
        area = area_risk.lookup(location, now)
        if area["known"] and area["level"] != "normal":
            place += 2 if area["level"] == "high" else 1
            up.append(f"פשיעה באזור: פי {area['ratio']:.1f} מהחציון בעיר")
        ctx = context_risk.assess(dict(location, is_precise=True), now=now)
        place += ctx["score"]
        if ctx["phase"] == "night":
            up.append("לילה")
        if ctx["phase"] == "night" and ctx["lighting"] == "dark":
            up.append("רחוב בלי עמודי תאורה קרובים")
        safe = nearest_safe_place(location, places)
        if safe:
            place = max(0, place - (2 if safe["distance_m"] <= SAFE_NEAR_M else 1))
            down.append(f"{safe['type_label']} במרחק {int(round(safe['distance_m'], -1))} מ'")
        if not area["known"]:
            notes.append("אין נתוני פשיעה לאזור הזה. זה לא אומר שהוא בטוח.")
    else:
        notes.append("אין כרגע מיקום מדויק, ולכן אי אפשר לדעת את רמת האזור.")
    pts, top = sound_points(sounds, now)
    if top:
        mins = int((now - top["ts"]) // 60)
        name = SOUND_HE.get(top["category"]) or top.get("label_he") or "צליל חריג"
        up.append(f"נשמע צליל סכנה: {name} ({'עכשיו' if mins < 1 else 'לפני דקה' if mins == 1 else f'לפני {mins} דקות'})")
    if not listening:
        notes.append("המיקרופון לא מאזין כרגע, ולכן צלילים לא נכללים.")
    score = place + pts
    level = "high" if score >= LEVEL_HIGH else "medium" if score >= LEVEL_MEDIUM else "low"
    if level == "low" and not (area["known"] or safe):
        level = "unknown"
    return {"level": level, "level_he": LEVEL_HE[level], "score": score, "up": up, "down": down, "notes": notes}
