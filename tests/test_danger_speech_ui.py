# -*- coding: utf-8 -*-
"""שיח אלים בממשק: מתג למבוגר/ת, בלי מתג לילד/ה, חלון ניטרלי בלי צליל, ומד הסכנה שמתעדכן מיד."""
import time
from types import SimpleNamespace
from unittest import mock

import pytest

import danger_speech as DS
import hazard_alert_ui
import hazard_alerts as HA
from test_first_aid import _texts
from test_ui_navigation import app  # noqa: F401


def test_profile_switch_for_adult_and_none_for_child(app):  # noqa: F811
    a, root = app
    p = a.screens["profile"]
    p.refresh_danger_speech()
    assert any("להתריע על שיח אלים" in t for t in _texts(p.speech_box)) and p.speech_var.get()
    p.speech_var.set(False)
    p._set_danger_speech()
    assert not DS.enabled(a.username)
    a.client = SimpleNamespace(guardian_links=lambda: {"links": [], "child_lock_until": time.time() + 9e7}, token="t",
                               base_url="x")
    a._on_server_notification({"type": "guardian_update", "payload": {}})
    end = time.time() + 5
    while time.time() < end and not any("פעיל תמיד" in t for t in _texts(p.speech_box)):
        root.update()
        time.sleep(0.02)
    texts = _texts(p.speech_box)
    assert any("פעיל תמיד" in t for t in texts) and not any("להתריע על שיח אלים" in t for t in texts)
    assert DS.enabled(a.username)
    a.client = None


def test_new_sound_refreshes_the_meter_at_once(app):  # noqa: F811
    a, root = app
    meter = a.screens["home"].danger_meter
    with mock.patch.object(meter, "refresh") as refresh:
        a.engine.on_danger_changed()
        end = time.time() + 2
        while time.time() < end and not refresh.called:
            root.update()
            time.sleep(0.01)
        assert refresh.called


def test_popup_does_not_say_what_was_heard(app):  # noqa: F811
    pytest.importorskip("winsound")
    a, root = app
    m = HA.AlertManager()
    det = DS.detection({"kind": "threat", "phrases": 1, "loud_phrases": 1}, child=False)
    _, alert = m.decide(det)
    with mock.patch("winsound.MessageBeep") as beep:
        w = hazard_alert_ui.HazardAlertWindow(root, a, alert, prefs=dict(HA.DEFAULTS))
        root.update()
        texts = " ".join(t for t in _texts(w) if t)
        w._close()
    assert "הכול בסדר?" in texts and "איום" not in texts and "אלים" not in texts and not beep.called
