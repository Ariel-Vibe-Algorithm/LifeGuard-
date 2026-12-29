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


def test_without_crime_data_only_the_sound_decides():
    far = dict(LOC, is_precise=False, source="ip")
    for kw in ({"known": False}, {"known": False, "night": True}, {"loc": None}, {"loc": far},
               {"loc": dict(LOC, timestamp=NOW - 3600)}):
        quiet = run(**kw)
        assert quiet["level"] == "low" and quiet["level_he"] == "לא נשמעה סכנה"          # not "looks safe"
        assert run(sounds=[snd("danger_sound")], **kw)["level_he"] == "לא בטוח"
        assert run(sounds=[snd("gunshot", "high")], **kw)["level"] == "high"
    assert run()["level_he"] == "נראה בטוח"


def test_never_says_unknown_and_never_green_when_nothing_is_checked():
    r = run(known=False, listening=False)
    assert r["level"] == "off" and r["level_he"] == "ההאזנה כבויה"
    assert run(listening=False)["level"] == "low"                                      # crime data is still there
    assert not any("לא ידוע" in t for t in list(D.LEVEL_HE.values()) + [D.LEVEL_HE_SOUND_ONLY])


def test_engine_asks_again_soon_while_there_is_no_location_yet():
    import engine
    e = types.SimpleNamespace(state=engine.State.IDLE, _meter_loc={"checked": 0.0, "loc": None}, _meter_rating=None,
                              _voice_listener=None, hazard_monitor=mock.Mock(recent_sounds=lambda: []),
                              DANGER_METER_LOCATION_S=30)
    with mock.patch.object(engine.location_module, "get_location", return_value={"available": False}) as get, \
         mock.patch.object(engine.time, "time", side_effect=lambda: clock[0]):
        for clock in ([1000.0], [1002.0], [1005.0]):
            engine.LifeGuardEngine.danger_level(e)
        assert get.call_count == 2
        get.return_value = dict(LOC, timestamp=1010.0)
        for clock in ([1010.0], [1016.0], [1041.0]):
            engine.LifeGuardEngine.danger_level(e)
        assert get.call_count == 4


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


def rate(safe, ago=60, **kw):
    return dict({"safe": safe, "ts": NOW - ago, "lat": LOC["lat"], "lon": LOC["lon"]}, **kw)


def rated(rating, sounds=(), loc=LOC, known=True):
    a = {"known": known, "ratio": 2.4, "level": "high" if known else "unknown", "sensitivity": 0}
    c = {"score": 1, "phase": "night", "lighting": "unknown"}
    with mock.patch.object(area_risk, "lookup", return_value=a), mock.patch.object(context_risk, "assess", return_value=c):
        return D.assess(loc, sounds, now=NOW, listening=True, places=[], rating=rating)


def test_the_users_rating_wins_over_the_place():
    assert rated(None)["level"] == "high"
    assert rated(rate(True))["level"] == "low" and rated(rate(True))["rated"] is True
    assert rated(rate(True), known=False)["level"] == "low"
    assert run(places=[POLICE])["level"] == "low"
    assert rated(rate(False), known=False)["level"] == "high"


def test_a_safe_rating_clears_earlier_sounds_but_never_a_new_one():
    assert rated(rate(True, ago=60), [snd("gunshot", "high", ago=90)])["level"] == "low"
    assert rated(rate(True, ago=60), [snd("gunshot", "high", ago=5)])["level"] == "high"


def test_a_rating_ends_after_an_hour_or_when_moving_away():
    assert rated(rate(True, ago=3700))["rated"] is None
    assert rated(rate(True, lat=LOC["lat"] + 0.01))["rated"] is None
    assert rated(rate(True, lat=None, lon=None))["rated"] is True


def test_engine_keeps_the_rating_in_memory_only():
    import engine
    e = types.SimpleNamespace(_meter_loc={"loc": dict(LOC, timestamp=None)}, _meter_rating=None)
    engine.LifeGuardEngine.rate_danger(e, False)
    assert e._meter_rating["safe"] is False and e._meter_rating["lat"] == LOC["lat"]
    engine.LifeGuardEngine.rate_danger(e, None)
    assert e._meter_rating is None


def test_indicator_shows_opens_and_rates(shared_root):
    import danger_meter_ui
    app = types.SimpleNamespace(username="meter-ui", root=shared_root, engine=mock.Mock(), _post=lambda f, *a: f(*a))
    res = {"level": "high", "level_he": D.LEVEL_HE["high"], "up": ["לילה"], "down": [], "notes": [], "rated": False}
    with mock.patch.object(D, "enabled", return_value=True), mock.patch.object(D, "set_enabled") as saved:
        ind = danger_meter_ui.DangerIndicator(shared_root, app)
        ind._apply(res)
        assert "לא בטוח" in ind.button.cget("text")
        ind.open()
        assert "לילה" in ind.why.cget("text") and ind.undo.winfo_manager()
        ind.rate(True)
        app.engine.rate_danger.assert_called_once_with(True)
        ind.toggle()
        saved.assert_called_once_with("meter-ui", False)
        ind._apply(res)                                    # a late result doesn't bring it back
        assert "כבוי" in ind.button.cget("text") and not ind.rate_box.winfo_manager()
    ind.window.destroy()
    ind.button.destroy()


def test_a_fresh_danger_sound_is_enough_in_a_quiet_area():
    assert run()["level_he"] == "נראה בטוח"
    assert run(sounds=[snd("danger_sound")])["level_he"] == "לא בטוח"
    assert run(sounds=[snd("danger_sound")], places=[POLICE])["level"] == "medium"
    assert run(sounds=[snd("danger_sound", ago=300)])["level"] == "low"                # one voice-like sound fades fast
    assert run(sounds=[snd("alarm", "low")])["level"] == "low"


def unsure(ago=5, **kw):
    return dict(snd("danger_sound", ago=ago), confirmed=False, **kw)


def test_a_sound_only_one_model_heard_needs_more_basis():
    for known in (True, False):
        r = run(sounds=[unsure()], known=known)
        assert r["level"] == "low" and r["level_he"] == "בודקים צליל" and "לא ברור" in r["up"][0]   # never "looks safe"
        assert run(sounds=[unsure(20), unsure(5)], known=known)["level_he"] == "לא בטוח"            # it came back
        assert run(sounds=[snd("danger_sound", ago=6), unsure(5)], known=known)["level_he"] == "לא בטוח"
    assert run("elevated", 1.6, sounds=[unsure()])["level_he"] == "לא בטוח"                         # a risky area


def test_a_glass_break_does_not_hold_the_level_for_ten_minutes():
    assert run(sounds=[snd("glass_break")])["level"] == "medium"
    assert run(sounds=[snd("glass_break", ago=300)])["level"] == "low"


def _monitor(sd, distress=None):
    rep = {"events": [], "quality": {"status": "ok"}, "distress": distress or {}, "sound_danger": sd}
    return hazard_monitor.HazardMonitor("u", analyze=lambda x, sr: rep, prefs_fn=lambda: {"danger_sound_memory": False})


@pytest.mark.parametrize("sd,want", [({"level": "high", "confirmed": True}, True),
                                     ({"level": "high", "confirmed": False}, False), ({"level": "none"}, False)])
def test_monitor_marks_whether_both_models_agree(sd, want):
    m = _monitor(sd, {"detected": True, "score": 1.0, "probability": 0.6})
    m.process(np.zeros(24000, np.float32), now=NOW)
    assert m.recent_sounds() and all(s["confirmed"] is want for s in m.recent_sounds())


def test_false_alarm_clears_the_sound_from_the_meter():
    m = _monitor({"level": "high", "confirmed": True})
    m.process(np.zeros(24000, np.float32), now=NOW)
    m.forget_alert({"id": "x", "category": "danger_sound"}, False)
    assert m.recent_sounds()
    m.forget_alert({"id": "x", "category": "danger_sound"}, True)
    assert m.recent_sounds() == []


def test_second_opinion_scream_against_laughter():
    import sound_confirm as C
    C._index()
    y = np.full((3, 521), 0.001)
    y[1, C._IDX["scream"][0]] = 0.5
    assert C.confirmed(y)
    y[2, C._IDX["confuser"][0]] = 0.99
    y[1, C._IDX["scream"][0]] = 0.05
    assert not C.confirmed(y) and C.confirmed(y, clap_score=1.5)
