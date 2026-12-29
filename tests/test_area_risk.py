# -*- coding: utf-8 -*-
"""
רגישות לצלילים לפי סיכון האזור (area_risk.py + hazard_monitor + engine):
- אזור מסוכן יותר -> סף נמוך יותר, ברצף; לעולם לא מעל הסף הרגיל.
- אזור לבדו לא מתריע. בלי נתונים / מיקום גס / ישן -> סף רגיל ו"לא ידוע".
- רמת הסכנה: הצליל ואז האזור. SOS לא מופעל. ברשומה אין מיקום.
"""
import csv
import json
import time

import numpy as np
import pytest

import area_risk as AR
import hazard_alerts as HA
import hazard_monitor as HM
from test_hazard_alerts import eng  # noqa: F401

HIGH = {"known": True, "ratio": 3.2, "level": "high", "sensitivity": 1.0}
NORMAL = {"known": True, "ratio": 0.8, "level": "normal", "sensitivity": 0.0}


def _cfg(cat):
    with open(AR.SENSITIVITY_PATH, encoding="utf-8") as fh:
        return json.load(fh)["categories"][cat]


def _loc(lat, lon, **kw):
    return {"available": True, "lat": lat, "lon": lon, "is_precise": True, "timestamp": time.time(), **kw}


def _report(scream=None, distress=None, events=()):
    base = _cfg("scream")["normal_threshold"]
    cand = [] if scream is None else [{"category": "scream", "label_he": "צרחה", "score": scream, "threshold": base,
                                       "detected": False, "detection_confidence": 0.4, "severity_prior": "medium",
                                       "margin": scream - base, "near_threshold": False, "model": "zero_shot"}]
    d = None if distress is None else {"score": distress, "detected": False, "probability": 0.6,
                                       "threshold": _cfg("distress_voice")["normal_threshold"]}
    return {"model_version": "t", "quality": {"status": "ok"}, "events": list(events), "candidates": cand, "distress": d}


def _event(cat, sev):
    return {"category": cat, "severity_prior": sev, "detection_confidence": 0.8, "label_he": cat, "score": 9.0,
            "threshold": 4.0, "model": "head", "near_threshold": False}


def _run(rep, area, prefs=None):
    shown = []
    mon = HM.HazardMonitor("dana", on_alert=lambda k, a: shown.append(a), analyze=lambda x, sr: rep,
                           prefs_fn=lambda: prefs or dict(HA.DEFAULTS), area_fn=lambda: area)
    mon.sequence_rule = None
    mon.process((np.random.default_rng(0).standard_normal(24000) * 0.05).astype(np.float32))
    return shown


def test_sensitivity_rises_with_area_risk_and_threshold_never_rises():
    s = [AR.sensitivity_for(r) for r in (0, 0.5, 1, 1.5, 2, 2.5, 3, 9)]
    assert s == sorted(s) and s[2] == 0 and s[4] == 0.5 and s[6] == s[7] == 1
    for cat in ("scream", "distress_voice", "alarm"):
        base = _cfg(cat)["normal_threshold"]
        t = [AR.lowered_threshold(cat, base, x) for x in (0, 0.25, 0.5, 1, 5)]
        assert t[0] == base and t == sorted(t, reverse=True) and t[3] < base
        assert t[4] == t[3] == pytest.approx(_cfg(cat)["max_sensitivity_threshold"])
    assert AR.lowered_threshold("gunshot", 7.0, 1.0) == 7.0                # לא נמדד - לא משתנה


def test_normal_thresholds_match_the_shipped_models():
    """אם מודל יוחלף בלי כיול מחדש של הרגישות - הבדיקה נופלת."""
    with np.load("models/hazard_audio.npz", allow_pickle=False) as d:
        card = json.loads(str(d["card"][0]))["categories"]
    with np.load("models/distress_head.npz", allow_pickle=False) as d:
        assert _cfg("distress_voice")["normal_threshold"] == json.loads(str(d["info"][0]))["threshold_logit"]
    for cat in ("scream", "alarm"):
        assert _cfg(cat)["normal_threshold"] == card[cat]["threshold"]


def test_lookup_real_areas_and_honest_unknown():
    AR._load(AR.AREAS_PATH, AR.gzip.open)
    data = AR._CACHE[AR.AREAS_PATH]
    assert len(data["areas"]) == 428 and "הלמ" in data["attribution"]
    city_hall = AR.lookup(_loc(32.0813, 34.7806))                           # כיכר רבין, תל אביב
    assert city_hall["known"] and city_hall["sensitivity"] == AR.sensitivity_for(city_hall["ratio"])
    sea = AR.lookup(_loc(32.08, 34.70))
    assert sea == AR.UNKNOWN and sea["level"] != "normal"                   # אין נתונים != בטוח
    p = (32.0813, 34.7806)
    assert not AR.lookup(_loc(*p, is_precise=False, source="ip"))["known"]
    assert not AR.lookup(_loc(*p, is_precise=False, source="windows_location", accuracy_m_estimate=900))["known"]
    assert AR.lookup(_loc(*p, is_precise=False, source="windows_location", accuracy_m_estimate=80))["known"]
    assert not AR.lookup(_loc(*p, timestamp=time.time() - 3600))["known"]
    assert AR.lookup(None) == AR.lookup({"available": False}) == AR.UNKNOWN


def test_areas_whose_code_is_another_place_are_unknown():
    """קודי המשטרה הם לפי חלוקת 2011. אזור שהגבול שלו ב-2022 הוא מקום אחר לא נכנס לאפליקציה (boundary_check.py)."""
    with open("model/violence_v2/dataset/boundary_overlap.csv", encoding="utf-8") as fh:
        overlap = {r["unit"]: r["overlap"] for r in csv.DictReader(fh)}
    bad = {u for u, v in overlap.items() if v and float(v) < 0.5}
    units = [a["unit"] for a in AR._load(AR.AREAS_PATH, AR.gzip.open)["areas"]]
    assert len(overlap) == 530 and len(bad) == 102 and len(units) == len(set(units))
    assert set(units) == set(overlap) - bad
    # הגבול ש"מורשה (מוסררה)", ירושלים, קיבלה בטעות: סומן כסיכון גבוה במרחק של כ-1.8 ק"מ מהשכונה
    assert AR.lookup(_loc(31.7892, 35.2082)) == AR.UNKNOWN


def test_polygon_with_hole():
    ring = [0, 0, 0, 10, 10, 10, 10, 0]
    hole = [4, 4, 4, 6, 6, 6, 6, 4]
    assert AR._inside(2, 2, [ring, hole]) and not AR._inside(5, 5, [ring, hole]) and not AR._inside(20, 2, [ring, hole])


def test_same_sound_alerts_only_in_a_dangerous_area(temp_env):
    c = _cfg("scream")
    quiet_scream = (c["normal_threshold"] + c["max_sensitivity_threshold"]) / 2
    for area in (NORMAL, dict(AR.UNKNOWN), None):
        assert _run(_report(scream=quiet_scream), area) == []
    shown = _run(_report(scream=quiet_scream), HIGH)
    assert len(shown) == 1 and shown[0]["severity"] == "medium" and AR.NOTE_HE in shown[0]["explanation"]
    c = _cfg("distress_voice")
    mid = (c["normal_threshold"] + c["max_sensitivity_threshold"]) / 2
    assert _run(_report(distress=mid), NORMAL) == []
    assert _run(_report(distress=mid), HIGH)[0]["category"] == "distress_voice"


def test_area_alone_never_alerts(temp_env):
    assert _run(_report(), HIGH) == []
    assert _run(_report(scream=0.0, distress=-5.0), HIGH) == []


def test_danger_level_is_sound_first_then_area(temp_env):
    rep = _report(events=[_event("scream", "medium")])
    assert _run(rep, NORMAL)[0]["severity"] == "medium" and _run(rep, None)[0]["severity"] == "medium"
    assert _run(rep, HIGH)[0]["severity"] == "high"
    assert AR.danger_level("low", HIGH) == "low" and AR.danger_level("info", HIGH) == "info"
    assert AR.danger_level("high", NORMAL) == "high"                        # אזור רגיל לא מוריד סכנה
    assert AR.danger_level("medium", HIGH, area_lowered=True) == "medium"


def test_record_has_level_but_no_location(temp_env):
    _run(_report(events=[_event("scream", "medium")]), HIGH)
    rec = HA.list_alerts("dana")[0]["record"]
    assert rec["meta"]["area_level"] == "high" and rec["meta"]["sound_severity"] == "medium"
    assert not any(k in str(rec) for k in ("lat", "lon", "ratio"))


def test_broken_area_lookup_keeps_normal_detection(temp_env):
    def boom():
        raise RuntimeError("gps")
    mon = HM.HazardMonitor("dana", analyze=lambda x, sr: _report(events=[_event("explosion", "high")]), area_fn=boom,
                           prefs_fn=lambda: dict(HA.DEFAULTS))
    assert [k for k, *_ in mon.process(np.full(24000, 0.01, np.float32))] == ["new"]


def test_engine_uses_location_respects_setting_and_expires(eng, monkeypatch):  # noqa: F811
    import engine as em
    calls = []
    monkeypatch.setattr(em.location_module, "get_location",
                        lambda *a, **k: calls.append(k) or _loc(32.0813, 34.7806))
    a = eng._hazard_area()
    assert a["known"] and calls == [{"allow_ip_fallback": False}]           # מיקום IP לא משמש
    eng._hazard_area()
    assert len(calls) == 1                                                 # מטמון
    monkeypatch.setattr(em.location_module, "get_location", lambda *a, **k: {"available": False})
    eng._hz_area["checked"] = 0
    assert eng._hazard_area()["known"]                                     # נפילת מיקום רגעית
    eng._hz_area["located"] -= AR.FRESH_SECONDS + 1
    assert eng._hazard_area() is None                                      # ישן מדי -> לא ידוע
    AR.set_enabled(eng.username, False)
    before = len(calls)
    eng._hz_area["checked"] = 0
    assert eng._hazard_area() is None and len(calls) == before             # כבוי -> לא ניגשים למיקום


def test_runtime_report_exposes_undetected_candidates():
    import audio_intel as AI
    rep = AI.analyze(np.random.default_rng(1).standard_normal(24000).astype(np.float32) * 0.05, 16000)
    if rep is None:
        pytest.skip("YAMNet / LiteRT לא זמין")
    assert rep["candidates"] and not any(r["detected"] for r in rep["candidates"])
    assert "candidates" not in AI.compact(rep)
