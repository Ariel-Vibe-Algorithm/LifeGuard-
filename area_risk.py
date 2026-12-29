# -*- coding: utf-8 -*-
"""
area_risk.py - רמת הסיכון של האזור שבו נמצאים, והשפעתה על רגישות זיהוי הצלילים (hazard_monitor).

הרעיון: הצליל הוא הראיה. האזור רק קובע כמה ראיה צריך. ככל שהאזור מסוכן יותר, הסף לזיהוי צליל נמוך יותר.

- **יחס האזור** = תחזית לשיעור תיקי האלימות והאיומים לתושב חלקי החציון של אותה עיר (model/violence_v2). 2 ומעלה =
  המודל מסמן את האזור כסיכון גבוה. דיווחים שהמשתמש/ת אישר/ה יכולים להעלות אותו (area_updates).
- **רגישות** 0..1 עולה ברצף: יחס 1 (אזור רגיל) -> 0, יחס 2 -> 0.5, יחס 3 ומעלה -> 1. זו מדיניות, לא מספר שנלמד.
- **הסף** יורד באופן לינארי מהסף הרגיל (רגישות 0) לסף המרבי שנמדד (models/area_sensitivity.json, רגישות 1).

בטיחות:
- אזור לבדו לעולם לא מתריע ולא מפעיל SOS. בלי צליל מעל הסף אין כלום.
- אין נתונים / אין מיקום טוב / מיקום ישן -> "לא ידוע" והסף הרגיל. לעולם לא "בטוח", והסף לעולם לא עולה מעל הרגיל.
- הכל במחשב: המיקום לא נשמר ולא נשלח מכאן, וברשומת ההתראה נשמרת רק הרמה (בלי שם אזור ובלי קואורדינטות).

מקור הגבולות: הלשכה המרכזית לסטטיסטיקה (הלמ"ס), אזורים סטטיסטיים 2022. נבנה ע"י research_tools/build_area_risk.py.
קודי המשטרה הם לפי חלוקת 2011, ולכן 102 אזורים שהגבול שלהם לא תואם הוסרו והם "לא ידוע" (model/violence_v2/boundary_check.py).
"""
import gzip
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
AREAS_PATH = os.path.join(HERE, "models", "area_risk.json.gz")
SENSITIVITY_PATH = os.path.join(HERE, "models", "area_sensitivity.json")
RATIO_NORMAL, RATIO_HIGH, RATIO_MAX = 1.0, 2.0, 3.0
MAX_ACCURACY_M = 150          # אזור סטטיסטי הוא כמה מאות מטרים; מיקום גס יותר לא אומר באיזה אזור נמצאים
FRESH_SECONDS = 600
_KEY = "area_sensitivity"
_CACHE = {}
UNKNOWN = {"known": False, "ratio": None, "level": "unknown", "sensitivity": 0.0}
NOTE_HE = "באזור הזה הסיכון גבוה מהרגיל בעיר (תיקי אלימות ואיומים, או דיווח שלך), ולכן הזיהוי כאן רגיש יותר"


def _load(path, opener):
    if path not in _CACHE:
        try:
            with opener(path, "rt", encoding="utf-8") as fh:
                _CACHE[path] = json.load(fh)
        except (OSError, ValueError):      # אין קובץ / פגום = אין נתוני אזור, לא תקלה
            _CACHE[path] = None
    return _CACHE[path]


def sensitivity_for(ratio):
    return min(1.0, max(0.0, (float(ratio) - RATIO_NORMAL) / (RATIO_MAX - RATIO_NORMAL)))


def level_for(ratio):
    return "high" if ratio >= RATIO_HIGH else "elevated" if ratio > RATIO_NORMAL else "normal"


def _inside(y, x, rings):
    """זוגי/אי-זוגי על כל הטבעות יחד (מטפל גם בחורים). טבעת = [lat, lon, lat, lon, ...] במאה-אלפיות מעלה."""
    odd = False
    for r in rings:
        y1, x1 = r[-2], r[-1]
        for i in range(0, len(r), 2):
            y2, x2 = r[i], r[i + 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                odd = not odd
            y1, x1 = y2, x2
    return odd


def usable_location(location, now=None):
    """מיקום מדויק וטרי מספיק כדי לדעת באיזה אזור נמצאים."""
    now = time.time() if now is None else now
    if not location or not location.get("available", True) or location.get("lat") is None or location.get("lon") is None:
        return False
    acc = location.get("accuracy_m_estimate")
    good = location.get("is_precise") or (location.get("source") == "windows_location" and acc and acc <= MAX_ACCURACY_M)
    return bool(good) and now - float(location.get("timestamp") or now) <= FRESH_SECONDS


def lookup(location, now=None):
    """location: dict של location_module. -> {known, ratio, level, sensitivity}."""
    if not usable_location(location, now):
        return dict(UNKNOWN)
    data = _load(AREAS_PATH, gzip.open)
    y, x = float(location["lat"]) * 1e5, float(location["lon"]) * 1e5
    for a in (data or {}).get("areas", []):
        s, w, n, e = a["box"]
        if s <= y <= n and w <= x <= e and any(_inside(y, x, rings) for rings in a["polys"]):
            r = a["ratio"]
            return {"known": True, "ratio": r, "level": level_for(r), "sensitivity": sensitivity_for(r)}
    return dict(UNKNOWN)


def lowered_threshold(category, base, sensitivity):
    """הסף לקטגוריה ברגישות נתונה. קטגוריה שלא נמדדה -> base. לעולם לא מעל base."""
    c = ((_load(SENSITIVITY_PATH, open) or {}).get("categories") or {}).get(category)
    if not c or sensitivity <= 0:
        return base
    return base - min(1.0, sensitivity) * max(0.0, base - float(c["max_sensitivity_threshold"]))


def apply_to_report(report, area):
    """עותק של דו"ח audio_intel שבו נוספו צלילים שעברו רק את הסף המונמך (area_lowered). בלי שינוי בזיהויים הרגילים."""
    s = float((area or {}).get("sensitivity") or 0.0)
    if not report or s <= 0:
        return report
    out = dict(report, events=list(report.get("events") or []))
    for row in report.get("candidates") or []:
        thr = lowered_threshold(row["category"], row["threshold"], s)
        if not row.get("detected") and thr < row["threshold"] and row["score"] >= thr:
            out["events"].append(dict(row, detected=True, area_lowered=True, near_threshold=True,
                                      normal_threshold=row["threshold"], threshold=round(thr, 4)))
    d = report.get("distress") or {}
    if d.get("score") is not None and not d.get("detected"):
        base = d.get("threshold")
        if base is None:
            import acoustic_ai_module
            base = acoustic_ai_module.threshold()
        thr = lowered_threshold("distress_voice", base, s)
        if thr < base and d["score"] >= thr:
            out["distress"] = dict(d, detected=True, area_lowered=True, threshold=round(thr, 4))
    return out


def danger_level(sound_severity, area, area_lowered=False):
    """רמת הסכנה של ההתראה: קודם הצליל, ואז האזור. צליל בינוני שעבר את הסף הרגיל באזור בסיכון גבוה -> גבוהה.
    צליל שזוהה רק בזכות הרגישות המוגברת לא מועלה (האזור כבר "נספר" פעם אחת), וצליל חלש/מידע נשאר כמו שהוא."""
    if sound_severity == "medium" and not area_lowered and (area or {}).get("level") == "high":
        return "high"
    return sound_severity



# ================================================================= the sound-danger model (sound_danger.py)
def sound_ratio(area):
    """The ratio sound_danger.threshold uses, from a lookup() result. Unknown area -> None (= base threshold)."""
    if not area or not area.get("known") or area.get("ratio") is None:
        return None
    return float(area["ratio"])


def ratio_at(location, username=None, now=None):
    """Area ratio for the risk assessment after a trigger. None when the user turned area sensitivity off,
    or the area is unknown; None never means "safe"."""
    if username is not None and not enabled(username):
        return None
    import area_updates
    return sound_ratio(area_updates.apply(lookup(location, now), username, location, now))

# ================================================================= הגדרה (ברירת מחדל: פעיל)
def enabled(username):
    try:
        import incident_store
        return incident_store.get_setting(username, _KEY, None) != "off"
    except Exception:  # noqa: BLE001 - אי אפשר לקרוא את ההעדפה -> לא משתמשים במיקום
        return False


def set_enabled(username, on):
    import incident_store
    incident_store.set_setting(username, _KEY, "on" if on else "off")
