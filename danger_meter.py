# -*- coding: utf-8 -*-
"""
danger_meter.py - רמת הסכנה סביב המשתמש/ת עכשיו, לאינדיקטור הקטן במסך הבית ("נראה בטוח" / "לא נשמעה סכנה" / "לא בטוח").

מקורות:
- **המקום**: פשיעה באזור ביחס לחציון העיר (area_risk), לילה ורחוב בלי תאורה (context_risk). מעלים.
- **מקום בטוח קרוב**: תחנת משטרה, תחנת כיבוי או בית חולים עם מיון (הרשימה המובנית, בלי אינטרנט). מוריד.
- **צלילי סכנה** שמודלי הקול זיהו ב-10 הדקות האחרונות (hazard_monitor). מעלים.
- **הדירוג של המשתמש/ת** ("בטוח כאן" / "לא בטוח כאן"): גובר על המקום, לשעה ועד 200 מ' משם. נשמר בזיכרון בלבד.
  "בטוח" מאפס את המקום ואת הצלילים שלפני הדירוג; צליל סכנה חדש אחריו נספר כרגיל.

כללים:
- **עוצמת קול היא לא קלט.** אין כאן מד רעש ואין RMS: רק סוג הצליל שהמודל זיהה. דיבור חזק לא מעלה את הרמה.
- **הצליל קודם לאזור**: צליל סכנה טרי אחד ששני המודלים מסכימים עליו (sound_confirm) מספיק ל"לא בטוח", גם באזור עם מעט פשיעה.
- צליל של קול אנושי (צרחה, קול מצוקה) דומה לפעמים לצחוק ולשמחה, ולכן פעם אחת נשכחת מהר יותר מחזרה.
- מקום בטוח מוריד רק את חלק המקום. צרחה ליד תחנת משטרה היא עדיין צרחה.
- אין מיקום מדויק או אין נתוני פשיעה לאזור -> **רק הצלילים קובעים** (החלטת בעל המוצר 22.12.2026: תמיד יש אינדיקטור,
  לעולם לא "לא ידוע"). אז כתוב "לא נשמעה סכנה", ולא "נראה בטוח": אין לנו מידע על המקום עצמו. גם צליל סכנה אחד
  מספיק ל"לא בטוח", כי אין ראיה אחרת. ההאזנה כבויה ואין מידע על המקום -> "ההאזנה כבויה" (אין מה לבדוק).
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

RATING_S = 3600               # דירוג תקף שעה, ובאותו מקום
RATING_M = 200

LEVEL_MEDIUM = 2
LEVEL_HIGH = 3
LEVEL_HE = {"low": "נראה בטוח", "medium": "לא בטוח", "high": "לא בטוח", "off": "ההאזנה כבויה"}
LEVEL_HE_SOUND_ONLY = "לא נשמעה סכנה"
LEVEL_HE_CHECKING = "בודקים צליל"
SOUND_HE = {"distress_voice": "קול מצוקה", "scream": "צרחה", "danger_sound": "צרחה או מכה",
            "violent_speech": "שיח אלים או מאיים"}


def enabled(username):
    """פעיל כברירת מחדל (בקשת בעל המוצר); אפשר לכבות בחלון האינדיקטור."""
    try:
        import incident_store
        return incident_store.get_setting(username, _KEY, None) != "off"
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
    # until = סוף מקטע הקול (צליל מדווח כבר בתחילתו, hazard_monitor); בלי until - הזמן שבו דווח
    voices = [s.get("until", s["ts"]) for s in sounds if s["category"] in VOICE_KINDS]
    for s in sounds:
        age = now - s["ts"]
        if age < 0 or age > SOUND_FADE_S:
            continue
        pts = SOUND_POINTS.get(s["severity"], 0)
        if s["category"] in VOICE_KINDS and not any(
                REPEAT_MIN_GAP_S <= abs(t - s.get("until", s["ts"])) <= REPEAT_S for t in voices):
            pts = min(pts, 1)
        if age > SOUND_FULL_S:
            pts = max(0, pts - 1)
        if pts and (pts > best or (pts == best and
                (s.get("confirmed", True), s["ts"]) > (top.get("confirmed", True), top["ts"]))):
            best, top = pts, s
    return best, top


def rating_applies(rating, location, now):
    """דירוג = {"safe", "ts", "lat", "lon"}; בלי מיקום (באחד מהצדדים) - לפי הזמן בלבד."""
    if not rating or not 0 <= now - rating["ts"] <= RATING_S:
        return False
    if rating.get("lat") is None or not area_risk.usable_location(location, now):
        return True
    import map_module
    return map_module._haversine_m(rating["lat"], rating["lon"], float(location["lat"]),
                                   float(location["lon"])) <= RATING_M


def assess(location, sounds=(), now=None, listening=False, places=None, rating=None, username=None):
    """-> {"level", "level_he", "score", "up": [...], "down": [...], "notes": [...]}. טקסטים בעברית לתצוגה."""
    import context_risk
    now = time.time() if now is None else now
    up, down, notes = [], [], []
    place, area, safe = 0, dict(area_risk.UNKNOWN), None
    precise = area_risk.usable_location(location, now)
    if precise:
        import area_updates
        area = area_updates.apply(area_risk.lookup(location, now), username, location, now)
        if area["known"]:
            if area["level"] != "normal":
                place += 2 if area["level"] == "high" else 1
                up.append("דיווחת שהמקום הזה לא בטוח" if area.get("reported")
                          else f"אלימות ואיומים באזור: תחזית של פי {area['ratio']:.1f} מהחציון בעיר")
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
            notes.append("אין נתוני פשיעה לאזור הזה, ולכן רק הצלילים קובעים.")
    else:
        notes.append("אין כרגע מיקום מדויק, ולכן רק הצלילים קובעים.")
    rated = rating["safe"] if rating_applies(rating, location, now) else None
    if rated:
        place = 0
        sounds = [s for s in sounds if s["ts"] > rating["ts"]]
        down.append("דירגת: בטוח כאן")
    elif rated is False:
        up.append("דירגת: לא בטוח כאן")
    pts, top = sound_points(sounds, now)
    if top:
        mins = int((now - top["ts"]) // 60)
        name = SOUND_HE.get(top["category"]) or top.get("label_he") or "צליל חריג"
        unsure = not top.get("confirmed", True) and pts < LEVEL_MEDIUM
        up.append(f"{'נשמע צליל לא ברור, אולי' if unsure else 'נשמע צליל סכנה:'} {name} ({'עכשיו' if mins < 1 else 'לפני דקה' if mins == 1 else f'לפני {mins} דקות'})")
    if not listening:
        notes.append("ההאזנה כבויה, ולכן צלילים לא נבדקים. מפעילים בכפתור \"פקודת קול\" במסך הבית.")
    sound_only = not (area["known"] or safe or rated is not None)
    # הצליל קודם: צליל סכנה טרי מספיק ל"לא בטוח" בכל מקום, גם באזור עם מעט פשיעה. האזור רק מוסיף
    # קול שרק מודל אחד שמע פעם אחת (אולי צחוק): לא מספיק לבדו. חזרה בתוך דקה (ניקוד 2) או אזור בסיכון - כן
    checking = bool(top and not top.get("confirmed", True) and pts < LEVEL_MEDIUM)
    if pts and not checking and (
            sound_only or (top["severity"] in ("medium", "high") and now - top["ts"] <= SOUND_FULL_S)):
        pts = max(pts, LEVEL_MEDIUM)
    score = max(place + pts, LEVEL_HIGH if rated is False else 0)
    level = "high" if score >= LEVEL_HIGH else "medium" if score >= LEVEL_MEDIUM else "low"
    if level == "low" and sound_only and not listening:
        level = "off"
    text = LEVEL_HE_SOUND_ONLY if level == "low" and sound_only else LEVEL_HE[level]
    if level == "low" and checking:
        text = LEVEL_HE_CHECKING
        notes.append("צחוק, קהל וילדים נשמעים לפעמים דומה לצרחה. אם הצליל יחזור, הרמה תעלה.")
    return {"level": level, "level_he": text, "score": score, "up": up, "down": down, "notes": notes,
            "rated": rated, "checking": top["ts"] if level == "low" and checking else None,
            "area_level": area["level"] if precise else None}
