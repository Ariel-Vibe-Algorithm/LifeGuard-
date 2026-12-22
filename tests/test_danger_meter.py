# -*- coding: utf-8 -*-
"""danger_meter: the area and danger sounds raise the level, a close safe place lowers it, loud speech does nothing."""
import types
from unittest import mock

import numpy as np
import pytest

import area_risk
import context_risk
import danger_meter as D
import hazard_monitor

NOW = 1_700_000_000.0
LOC = {"available": True, "lat": 32.08, "lon": 34.78, "is_precise": True, "timestamp": NOW}
POLICE = {"name": "x", "type": "police", "type_label": "תחנת משטרה", "lat": 32.0805, "lon": 34.78}      # ~55 m


def run(area="normal", ratio=1.0, night=False, sounds=(), places=(), loc=LOC, known=True, listening=True):
    a = {"known": known, "ratio": ratio if known else None, "level": area if known else "unknown", "sensitivity": 0}
    c = {"score": 1 if night else 0, "phase": "night" if night else "day", "lighting": "unknown"}
    with mock.patch.object(area_risk, "lookup", return_value=a), mock.patch.object(context_risk, "assess", return_value=c):
        return D.assess(loc, sounds, now=NOW, listening=listening, places=list(places))


def snd(category, severity="medium", ago=5):
    return {"ts": NOW - ago, "category": category, "severity": severity, "label_he": category}


def test_street_and_night_raise_the_level():
    assert run()["level"] == "low"
    assert run("high", 2.4)["level"] == "medium"
    assert run("high", 2.4, night=True)["level"] == "high"


def test_close_safe_place_lowers_the_place_part_only():
    r = run("high", 2.4, night=True, places=[POLICE])
    assert r["level"] == "low" and "תחנת משטרה" in r["down"][0]
    assert run(sounds=[snd("gunshot", "high")], places=[POLICE])["level"] == "high"


def test_far_or_non_er_places_do_not_count():
    assert D.nearest_safe_place(LOC, [dict(POLICE, lat=32.09)]) is None
    assert D.nearest_safe_place(LOC, [dict(POLICE, type="hospital", name="מרפאת שיניים", emergency="no")]) is None


def test_unknown_is_never_low():
    r = run(known=False)
    assert r["level"] == "unknown" and "לא אומר שהוא בטוח" in r["notes"][0]
    for loc in (None, dict(LOC, is_precise=False, source="ip"), dict(LOC, timestamp=NOW - 3600)):
        assert D.assess(loc, now=NOW, places=[POLICE])["level"] == "unknown"
    assert D.assess(None, [snd("gunshot", "high")], now=NOW)["level"] == "high"


def test_one_voice_like_sound_is_weak_and_a_repeat_counts_in_full():
    assert D.sound_points([snd("distress_voice")], NOW)[0] == 1
    assert D.sound_points([snd("distress_voice", ago=20), snd("danger_sound", ago=5)], NOW)[0] == 2
    assert D.sound_points([snd("scream"), snd("danger_sound")], NOW)[0] == 1        # one sound, two detectors
    assert D.sound_points([snd("glass_break")], NOW)[0] == 2


def test_sounds_fade():
    assert D.sound_points([snd("gunshot", "high", ago=300)], NOW)[0] == 2
    assert D.sound_points([snd("gunshot", "high", ago=700)], NOW) == (0, None)


@pytest.mark.parametrize("rms", [0.01, 0.2, 0.9])
def test_loudness_is_not_an_input(rms):
    quiet_report = {"events": [], "quality": {"status": "ok"}, "distress": {"detected": False, "score": -5},
                    "sound_danger": {"level": "none"}}
    m = hazard_monitor.HazardMonitor("u", analyze=lambda x, sr: quiet_report, prefs_fn=dict)
    m.process(np.full(48000, rms, np.float32), now=NOW)
    assert m.recent_sounds() == []


def test_monitor_notes_danger_sound_even_when_its_popup_is_off():
    rep = {"events": [], "quality": {"status": "ok"}, "distress": {}, "sound_danger": {"level": "high", "probability": .9}}
    shown = []
    m = hazard_monitor.HazardMonitor("u", analyze=lambda x, sr: rep, on_alert=lambda *a: shown.append(a),
                                     prefs_fn=lambda: {"danger_sound_listen": False, "danger_sound_memory": False})
    m.process(np.zeros(24000, np.float32), now=NOW)
    assert [s["category"] for s in m.recent_sounds()] == ["danger_sound"] and shown == []


def test_engine_freezes_the_display_in_silent_tracking():
    import engine
    e = types.SimpleNamespace(state=engine.State.SILENT_TRACKING)
    assert engine.LifeGuardEngine.danger_level(e) is None


def test_card_shows_the_level_only_after_it_is_turned_on(shared_root):
    import danger_meter_ui
    app = types.SimpleNamespace(username="meter-card", engine=mock.Mock(), _post=lambda f, *a: f(*a))
    with mock.patch.object(D, "enabled", return_value=False), mock.patch.object(D, "set_enabled") as saved:
        card = danger_meter_ui.DangerMeterCard(shared_root, app)
        card._apply({"level": "high", "level_he": "גבוהה", "up": ["לילה"], "down": [], "notes": []})
        assert card.level.cget("text") != "גבוהה"
        card.toggle()
        saved.assert_called_once_with("meter-card", True)
        card._apply({"level": "high", "level_he": "גבוהה", "up": ["לילה"], "down": [], "notes": []})
        assert card.level.cget("text") == "גבוהה" and "לילה" in card.why.cget("text")
        card.toggle()
    card.card.destroy()
