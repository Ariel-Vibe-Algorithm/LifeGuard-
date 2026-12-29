# -*- coding: utf-8 -*-
"""research_tools/sound_motion_report.py replays the rules on phone field-test logs (FieldTest.kt format)."""
import json

from research_tools import sound_motion_report as R


def _write(tmp_path, name, kind, rows, participant="p01", phone="A"):
    lines = [{"type": "start", "kind": kind, "participant": participant, "phone": phone, "t0_ms": 0, "notes": {}}] + rows
    p = tmp_path / name
    p.write_text("\n".join(json.dumps(r) for r in lines) + "\n", encoding="utf-8")
    return str(p)


def test_staged_events_and_daily_rates(tmp_path):
    staged = _write(tmp_path, "s.jsonl", "staged", [
        {"type": "w", "t": 30.0, "s": -0.2, "p": 0.3, "lv": "check"},       # event 1: sound check + impact -> sound_motion
        {"type": "m", "t": 31.0, "src": "impact", "c": 0.7},
        {"type": "mark", "t": 31.5, "label": "event"},
        {"type": "w", "t": 200.0, "s": 1.2, "p": 0.85, "lv": "high"},       # event 2: sound high, no motion
        {"type": "mark", "t": 200.5, "label": "event"},
        {"type": "m", "t": 400.0, "src": "struggle", "c": 0.6},             # event 3: motion only (2 kinds)
        {"type": "m", "t": 405.0, "src": "fall", "c": 0.7},
        {"type": "mark", "t": 402.0, "label": "event"},
        {"type": "w", "t": 600.0, "s": -1.0, "p": 0.1, "lv": "none"},       # event 4: nothing
        {"type": "mark", "t": 600.0, "label": "event"},
        {"type": "m", "t": 31.2, "src": "danger_sound", "c": 0.5},           # the phone's own sound signal: ignored
        {"type": "stop", "t": 700.0, "windows": 4, "marks": 4}])
    daily = _write(tmp_path, "d.jsonl", "daily", [
        {"type": "w", "t": 100.0, "s": -0.3, "p": 0.25, "lv": "check"},
        {"type": "w", "t": 101.5, "s": -0.3, "p": 0.25, "lv": "check"},     # same alert (merged)
        {"type": "w", "t": 5000.0, "s": -0.3, "p": 0.25, "lv": "check"},
        {"type": "m", "t": 5030.0, "src": "impact", "c": 0.7},              # -> one sound_motion question
        {"type": "stop", "t": 7200.0, "windows": 3, "marks": 0}], participant="p02")
    res = R.report([staged, daily])
    rec = {k: v["caught"] for k, v in res["staged"]["recall"].items()}
    assert res["staged"]["events"] == 4
    assert rec == {"sound_high": 1, "sound_check": 2, "motion_only": 1, "sound_motion": 2, "asked_on_phone": 0}
    assert res["daily"]["hours"] == 2.0
    assert res["daily"]["alerts"]["sound_check"] == 2 and res["daily"]["alerts"]["sound_motion"] == 1
    assert res["daily"]["per_hour"]["sound_motion"] == 0.5
    pre = json.load(open(R.PREREG, encoding="utf-8"))
    d = R.decide(res, pre)
    assert d["enough_data"] is False and d["decision"].startswith("not enough data")


def test_fusion_needs_two_kinds_within_90s_and_resets():
    assert R.fusion([(0, "danger_sound"), (50, "danger_sound")]) == []
    assert R.fusion([(0, "danger_sound"), (91, "impact")]) == []
    assert R.fusion([(0, "danger_sound"), (80, "impact"), (85, "fall")]) == [80]      # cleared after asking


def test_prereg_criteria_present():
    c = json.load(open(R.PREREG, encoding="utf-8"))["criteria"]
    assert c["sound_motion_recall_min"] == 0.90 and c["sound_motion_prompts_per_hour_max"] == 0.125


def test_prereg_is_locked_and_unchanged():
    import hashlib, os
    d = os.path.dirname(R.PREREG)
    want = open(os.path.join(d, "PREREG.lock"), encoding="utf-8").read().split()[0]
    assert hashlib.sha256(open(R.PREREG, "rb").read()).hexdigest() == want
    assert json.load(open(R.PREREG, encoding="utf-8"))["status"].startswith("LOCKED")
