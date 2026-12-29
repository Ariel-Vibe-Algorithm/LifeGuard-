# -*- coding: utf-8 -*-
"""The quiet question about an unclear sound: when it is asked, what each answer changes, and what is stored."""
import time
import types
from unittest import mock

import pytest

import danger_meter as D
import engine
import hazard_monitor
import sound_answers as SA

E = engine.LifeGuardEngine


def sound(ts, category="danger_sound", confirmed=False):
    return {"ts": ts, "category": category, "severity": "medium", "label_he": "x", "confirmed": confirmed, "score": 0.9}


@pytest.fixture
def eng(user):
    SA.clear(user)
    m = hazard_monitor.HazardMonitor(user, analyze=lambda x, sr: None, prefs_fn=dict)
    m.running = lambda: True
    e = types.SimpleNamespace(username=user, state=engine.State.IDLE, hazard_monitor=m, _voice_listener=object(),
                              _meter_loc={"checked": time.time(), "loc": None}, _meter_rating=None,
                              DANGER_METER_LOCATION_S=30, log=print, _hz_area={"checked": 1.0})
    e.rate_danger = lambda safe: E.rate_danger(e, safe)
    return e


def test_asks_only_about_an_unclear_sound(eng):
    assert E.danger_level(eng)["ask"] is None
    now = time.time()
    eng.hazard_monitor._sounds = [sound(now)]
    assert E.danger_level(eng)["ask"] == now
    eng.hazard_monitor._sounds = [sound(now, confirmed=True)]
    assert E.danger_level(eng)["ask"] is None
    eng.hazard_monitor._sounds = [sound(now)]
    eng.state = next(s for s in engine.State if s not in (engine.State.IDLE, engine.State.SILENT_TRACKING))
    assert E.danger_level(eng)["ask"] is None                                  # never in the middle of an event


def test_all_ok_clears_only_what_was_asked_about(eng, user):
    now = time.time()
    eng.hazard_monitor._sounds = [sound(now - 5), sound(now - 4, confirmed=True), sound(now - 5, "glass_break", True)]
    E.answer_sound(eng, True, now - 5)
    assert [(s["category"], s["confirmed"]) for s in eng.hazard_monitor.recent_sounds()] == \
        [("danger_sound", True), ("glass_break", True)]
    eng.hazard_monitor._sounds = [sound(now - 5), sound(now)]                  # a new sound after the question
    E.answer_sound(eng, True, now - 5)
    assert [s["ts"] for s in eng.hazard_monitor.recent_sounds()] == [now]
    assert eng._meter_rating is None                                           # not a "safe here" rating
    assert E.danger_level(eng)["ask"] is None                                  # not again within 10 minutes
    eng._sound_answered -= SA.ASK_EVERY_S
    assert E.danger_level(eng)["ask"] == now


def test_not_safe_raises_the_level(eng):
    now = time.time()
    eng.hazard_monitor._sounds = [sound(now)]
    E.answer_sound(eng, False, now)
    r = E.danger_level(eng)
    assert r["level"] == "high" and r["rated"] is False and r["ask"] is None


def test_stores_no_audio_and_no_location_and_a_failure_does_not_block(eng, user):
    now = time.time()
    eng.hazard_monitor._sounds = [sound(now)]
    eng._meter_loc["loc"] = {"available": True, "lat": 32.08, "lon": 34.78, "is_precise": True, "timestamp": now}
    E.answer_sound(eng, False, now)
    (row,) = SA.load(user)
    assert set(row) == {"ts", "ok", "category", "score", "area"} and row["ok"] is False and row["score"] == 0.9
    eng.hazard_monitor._sounds, eng._meter_rating = [sound(now)], None
    with mock.patch.object(SA, "_save", side_effect=OSError):
        E.answer_sound(eng, True, now)
    assert eng.hazard_monitor.recent_sounds() == []


def test_question_row_appears_and_answers_once(shared_root):
    import danger_meter_ui
    app = types.SimpleNamespace(username="ask-ui", root=shared_root, engine=mock.Mock(), _post=lambda f, *a: f(*a))
    res = {"level": "low", "level_he": D.LEVEL_HE_CHECKING, "up": [], "down": [], "notes": [], "rated": None, "ask": 7.0}
    with mock.patch.object(D, "enabled", return_value=True):
        ind = danger_meter_ui.DangerIndicator(shared_root, app)
        assert not ind.ask_row.winfo_manager()
        ind._apply(res)
        assert ind.ask_row.winfo_manager() and ind.window is None              # inline, no popup
        ind.answer(True)
        ind.answer(True)
        app.engine.answer_sound.assert_called_once_with(True, 7.0)
        assert not ind.ask_row.winfo_manager()
    ind.ask_row.destroy()
    ind.button.destroy()
