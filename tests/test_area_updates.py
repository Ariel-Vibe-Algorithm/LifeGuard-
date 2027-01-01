# -*- coding: utf-8 -*-
"""area_updates: a danger the user confirmed raises that place's level, fades with time, and never lowers official data."""
import time
import types

import pytest

import area_risk as AR
import area_updates as U
import danger_meter as D

NOW = 1_790_000_000.0
DAY = 86400
QUIET = {"known": True, "ratio": 0.7, "level": "normal", "sensitivity": 0.0}
HIGH = {"known": True, "ratio": 3.2, "level": "high", "sensitivity": 1.0}


def loc(lat=32.0813, lon=34.7806, ts=NOW, **kw):
    return {"available": True, "lat": lat, "lon": lon, "is_precise": True, "timestamp": ts, **kw}


@pytest.fixture
def u(user):
    U.clear(user)
    return user


def test_one_rating_raises_and_a_confirmed_event_makes_it_high(u):
    assert U.apply(QUIET, u, loc(), NOW) == QUIET
    assert U.record(u, loc(), "rated_unsafe", NOW)
    a = U.apply(QUIET, u, loc(), NOW)
    assert (a["level"], a["ratio"], a["reported"]) == ("elevated", 1.5, True)
    U.record(u, loc(), "event_confirmed", NOW + 60)                       # same place, same day: the stronger one counts
    assert U.count(u) == 1 and U.apply(QUIET, u, loc(), NOW)["level"] == "high"


def test_repeated_taps_do_not_add_up_but_other_days_do(u):
    for k in range(10):
        U.record(u, loc(ts=NOW + k), "rated_unsafe", NOW + k)
    assert U.count(u) == 1 and U.apply(QUIET, u, loc(), NOW + 20)["level"] == "elevated"
    for d in (2, 4):
        U.record(u, loc(ts=NOW + d * DAY), "rated_unsafe", NOW + d * DAY)
    assert U.apply(QUIET, u, loc(ts=NOW + 4 * DAY), NOW + 4 * DAY)["level"] == "high"


def test_fades_and_stays_local(u):
    U.record(u, loc(), "event_confirmed", NOW)
    assert U.apply(QUIET, u, loc(ts=NOW + 45 * DAY), NOW + 45 * DAY)["level"] == "elevated"
    assert U.apply(QUIET, u, loc(ts=NOW + 90 * DAY), NOW + 90 * DAY) == QUIET
    assert U.apply(QUIET, u, loc(lat=32.0863), NOW) == QUIET              # ~550 m away
    assert U.apply(QUIET, "someone_else", loc(), NOW) == QUIET


def test_never_lowers_and_unknown_area_only_goes_up(u):
    U.record(u, loc(), "rated_unsafe", NOW)
    assert U.apply(HIGH, u, loc(), NOW) == HIGH
    assert U.apply(dict(AR.UNKNOWN), u, loc(), NOW)["level"] == "elevated"
    assert U.forget_here(u, loc(), NOW) == 1
    assert U.apply(dict(AR.UNKNOWN), u, loc(), NOW) == AR.UNKNOWN and U.apply(HIGH, u, loc(), NOW) == HIGH


def test_needs_a_precise_location_and_the_setting(u, monkeypatch):
    assert not U.record(u, loc(is_precise=False, source="ip"), "rated_unsafe", NOW)
    assert not U.record(u, None, "rated_unsafe", NOW)
    assert not U.record(u, loc(), "sound_heard", NOW)                     # an unconfirmed sound is never stored
    U.record(u, loc(), "rated_unsafe", NOW)
    monkeypatch.setattr(AR, "enabled", lambda name: False)
    assert not U.record(u, loc(), "rated_unsafe", NOW) and U.apply(QUIET, u, loc(), NOW) == QUIET


def test_stored_through_the_encryption_and_rounded(u, monkeypatch):
    import storage
    written = []
    monkeypatch.setattr(storage, "protect_text", lambda t: written.append(t) or t)       # DPAPI exists on Windows only
    U.record(u, loc(lat=32.0813456, lon=34.7806789), "rated_unsafe", NOW)
    assert (U._load(u)[0]["lat"], U._load(u)[0]["lon"]) == (32.081, 34.781)
    assert len(written) == 1 and "32.081" in written[0]


def test_engine_rating_raises_meter_and_sound_sensitivity(u, monkeypatch):
    import context_risk
    import engine
    now = time.time()
    here = loc(ts=now)
    monkeypatch.setattr(AR, "lookup", lambda location, now=None: dict(QUIET))
    monkeypatch.setattr(context_risk, "assess", lambda *a, **k: {"score": 0, "phase": "day", "lighting": "unknown"})
    e = types.SimpleNamespace(username=u, _meter_loc={"loc": here}, _meter_rating=None, _hz_area={"checked": 9.0})
    assert AR.ratio_at(here, u) == 0.7
    engine.LifeGuardEngine.rate_danger(e, False)
    assert AR.ratio_at(here, u) == 1.5 and e._hz_area["checked"] == 0.0   # a more sensitive sound threshold here
    m = D.assess(here, now=now, listening=True, places=[], username=u)    # the 1 h rating is over: the place remembers
    assert m["score"] == 1, m
    assert "דיווחת" in m["up"][0]
    engine.LifeGuardEngine.rate_danger(e, True)
    assert AR.ratio_at(here, u) == 0.7


def test_confirmed_alert_updates_the_place_and_a_dismissed_one_does_not(u, monkeypatch):
    import engine
    import hazard_alerts
    monkeypatch.setattr(hazard_alerts, "record_response", lambda *a, **k: None)
    seen = []
    mon = types.SimpleNamespace(manager=types.SimpleNamespace(close=lambda *a: None), forget_alert=lambda *a: None)
    wait = types.SimpleNamespace(answered=lambda a: None)
    e = types.SimpleNamespace(username=u, hazard_monitor=mon, hazard_wait=wait, _confirm_danger_here=seen.append)
    for r in ("false_alarm", "dismiss", "safe_place"):
        engine.LifeGuardEngine.hazard_respond(e, {}, r)
    time.sleep(0.05)
    assert seen == []
    engine.LifeGuardEngine.hazard_respond(e, {}, "sos")
    time.sleep(0.2)
    assert seen == ["sound_confirmed"]
