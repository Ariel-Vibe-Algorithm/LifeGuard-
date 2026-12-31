# -*- coding: utf-8 -*-
"""
התראת סכנה בלי תשובה במשך דקה -> SOS (hazard_no_answer.py, engine.escalate_from_hazard, hazard_alert_ui):
בלי תשובה = SOS אחד לאנשי הקשר; כל תגובה, אירוע אחר, כיבוי בהגדרות או סוג שלא מעיד על סכנה = בלי SOS.
"""
import time
from types import SimpleNamespace
from unittest import mock

import pytest

import hazard_alerts as HA
import hazard_no_answer as NA
from engine import State
from test_hazard_alerts import _det, eng, win_factory  # noqa: F401 - fixtures


def _alert(eng, cat="scream", conf=0.7):  # noqa: F811
    a = HA.AlertManager().decide(_det(cat, conf=conf))[1]
    HA.record_alert(eng.username, a, shown=True)
    return a


def _wait(cond, sec=5.0):
    end = time.time() + sec
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


@pytest.fixture
def fast(eng):  # noqa: F811
    eng.hazard_wait.seconds = 0.3
    eng.opened = []
    eng.gateway.open_incident = lambda eid, **k: eng.opened.append(k)
    return eng


def test_default_is_one_minute_and_on(eng):  # noqa: F811
    assert eng.hazard_wait.seconds == 60 and HA.load_prefs(eng.username)["auto_sos"] is True


def test_no_answer_starts_one_sos_for_the_contacts(fast):
    a = _alert(fast)
    assert fast.hazard_wait.arm(a)
    first = fast.hazard_wait.deadline(a)
    time.sleep(0.05)
    fast.hazard_wait.arm(a)                                     # אותו אירוע שוב: הדקה לא מתארכת
    assert fast.hazard_wait.deadline(a) == first
    assert _wait(lambda: fast.state == State.ACTIVE_SOS and fast.opened)
    time.sleep(0.4)
    (sent,) = fast.opened
    assert sent["trigger"] == "wellness_no_response"
    assert fast.current_event["trigger_source"] == NA.SOURCE and not fast.current_event["no_siren"]
    assert any("לא הייתה תשובה" in r for r in sent["risk"]["reasons"])
    assert HA.list_alerts(fast.username)[0]["response"] == "no_answer"


@pytest.mark.parametrize("conf", [0.0, 0.5, 0.99])
@pytest.mark.parametrize("cat", NA.KINDS)
def test_server_accepts_it_as_unconfirmed(eng, cat, conf):  # noqa: F811
    """מתחת ל-0.4 השרת דוחה; מ-0.7 הוא מזעיק גם מתנדבים זרים - צליל שלא אומת צריך להיות באמצע."""
    from alert_gateway import risk_payload
    from server.privacy import PrivacyMixin
    trigger, risk = NA.risk(_alert(eng, cat, conf))
    p = risk_payload(risk)
    assert 0.4 <= p["confidence"] < 0.7
    fake = SimpleNamespace(_err=lambda *a: AssertionError(a))
    assert PrivacyMixin.activation_for(fake, trigger, p["confidence"])[1] \
        == "unconfirmed"


@pytest.mark.parametrize("response", [r for r in HA.RESPONSES if r != "no_answer"])
def test_any_answer_stops_it(fast, response):
    a = _alert(fast)
    fast.hazard_wait.arm(a)
    with mock.patch.object(fast, "trigger") as trig, mock.patch.object(fast, "_confirm_danger_here"):
        fast.hazard_respond(a, response)
        assert not fast.hazard_wait.arm(a)                      # גם אם החלון נשאר פתוח ומתעדכן
        time.sleep(0.5)
    trig.assert_not_called()


def test_only_kinds_that_mean_danger_and_the_switch(eng, monkeypatch):  # noqa: F811
    for cat in ("fireworks", "alarm", "impact", "glass_break"):
        assert not eng.hazard_wait.arm(_alert(eng, cat))
    HA.save_prefs(eng.username, {"auto_sos": False})
    assert not eng.hazard_wait.arm(_alert(eng, "gunshot"))
    talk = _alert(eng, "violent_speech")
    assert not eng.hazard_wait.arm(talk)
    import danger_speech
    monkeypatch.setattr(danger_speech, "is_child", lambda u: True)
    assert eng.hazard_wait.arm(talk)                            # אצל ילד/ה תמיד
    assert not eng.hazard_wait.arm(_alert(eng, "gunshot"))


def test_violent_speech_has_no_siren(fast):
    a = _alert(fast, "violent_speech", 0.0)
    with mock.patch.object(fast, "_start_tracking_threads") as start:
        fast.hazard_wait.arm(a)
        assert _wait(lambda: start.called)
    start.assert_called_once_with(include_siren=False, include_voice_warning=False)
    assert fast.state == State.ACTIVE_SOS                       # גלוי, כדי שאפשר יהיה לבטל


def test_silent_preference_is_respected(fast):
    with mock.patch.object(fast, "prefers_silent_escalation", return_value=True):
        fast.hazard_wait.arm(_alert(fast))
        assert _wait(lambda: fast.state == State.SILENT_TRACKING and fast.opened)
    assert fast.opened[0]["mode"] == "silent" and fast.opened[0]["trigger"] == "wellness_no_response"


def test_another_incident_cancels_the_wait(fast):
    fast.hazard_wait.arm(_alert(fast, "gunshot"))
    b = _alert(fast)
    fast.hazard_wait.arm(b)
    assert fast.trigger(force_panic=True, source="panic_button")
    assert fast.hazard_wait.deadline(b) is None
    time.sleep(0.5)
    assert fast.current_event["trigger_source"] == "panic_button" and len(fast.opened) == 1


def test_waking_from_sleep_starts_a_new_minute():
    fired, now = [], [1000.0]
    w = NA.NoAnswer(SimpleNamespace(username="x", escalate_from_hazard=fired.append), seconds=60, clock=lambda: now[0])
    a = {"id": "1", "category": "scream", "response": None}
    w.arm(a, {"auto_sos": True})
    now[0] += 3600
    w._expire("1")
    assert fired == [] and w.deadline(a) == now[0] + 60
    now[0] += 61
    w._expire("1")
    assert fired == [a]
    w.cancel_all()


def test_a_failed_history_write_does_not_stop_the_sos(fast):
    a = _alert(fast)
    with mock.patch.object(HA, "record_response", side_effect=OSError("disk full")):
        fast.hazard_wait.arm(a)
        assert _wait(lambda: fast.state == State.ACTIVE_SOS)
    assert a["response"] == "no_answer"


def test_confirming_calls_the_server_once(eng):  # noqa: F811
    from alert_gateway import AlertGateway
    assert eng.confirm_active_sos() is False                    # אין אירוע
    client = mock.Mock()
    client.create_incident.return_value = {"id": "inc_1"}
    gw = AlertGateway("x", client=client)
    st = {"server_id": "inc_1", "ops": [], "closed": False, "location": None, "location_sent_at": 0}
    gw._events["e"] = st
    gw.confirm("e")
    with mock.patch.object(gw, "connected", return_value=True):
        gw._step("e", st)
        gw._step("e", st)
    client.confirm_incident.assert_called_once_with("inc_1")


# ---------------------------------------------------------------- החלון
def test_window_counts_down_and_stops_on_false_alarm(win_factory):  # noqa: F811
    w, app = win_factory()                                      # gunshot
    assert "SOS" in w.wait_label.cget("text") and app.engine.hazard_wait.deadline(w.alert)
    w.show_reasons()                                            # עוד לפני שנבחרה סיבה
    assert app.engine.hazard_wait.deadline(w.alert) is None
    w.refresh(w.alert, updated=True)
    w._tick()
    assert w.wait_label.cget("text") == "" and app.engine.hazard_wait.deadline(w.alert) is None


def test_window_closes_when_nobody_answered(win_factory):  # noqa: F811
    w, _ = win_factory()
    w.alert["response"] = "no_answer"
    w._tick()
    assert w.closed and not w.winfo_exists()


def test_window_question_answered_after_the_minute_does_nothing(win_factory):  # noqa: F811
    w, app = win_factory()
    w._confirm = w.confirm = lambda *a: (w._close(), True)[1]   # הדקה נגמרה בזמן שאלת האישור
    with mock.patch.object(app.engine, "hazard_activate_sos") as sos:
        w.activate_sos()
    sos.assert_not_called()
