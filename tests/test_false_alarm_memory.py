# -*- coding: utf-8 -*-
"""The danger-sound listener remembers what the user marked "false alarm" (false_alarm_memory.py)."""
import numpy as np

import false_alarm_memory as FAM
import hazard_alerts as HA
import hazard_monitor as HM
import incident_store
import storage

DIM = 768


def _fp(seed, base=None, noise=0.0):
    v = np.random.default_rng(seed).standard_normal(DIM) if base is None else base + noise * np.random.default_rng(seed).standard_normal(DIM)
    return (v / np.linalg.norm(v)).astype(np.float32)


def _sd(fp, score=0.95, model="clap-test"):
    return {"detected": True, "level": "high", "probability": 0.8, "threshold": 0.05, "high_threshold": 0.65,
            "area_ratio": None, "area_tier": "unknown", "model": model, "score": score, "fingerprint": fp}


def _rep(sd):
    return {"events": [], "distress": None, "quality": {"status": "ok"}, "model_version": "t", "sound_danger": sd}


def _audio():
    return (np.random.default_rng(0).standard_normal(24000) * 0.05).astype(np.float32)


def _mon(user, holder, prefs=None):
    shown = []
    p = dict(HA.DEFAULTS, danger_sound_listen=True, danger_sound_walk_only=False, **(prefs or {}))
    mon = HM.HazardMonitor(user, on_alert=lambda k, a: shown.append(a), analyze=lambda x, sr: _rep(holder["sd"]),
                           prefs_fn=lambda: p)
    return mon, shown


def test_store_match_floor_model_age_and_clear(temp_env):
    a = _fp(1)
    assert FAM.count("dana") == 0 and not FAM.remembered("dana", a, 0.9, "m")
    assert FAM.add("dana", [a], "m", now=1000.0) == 1
    assert FAM.remembered("dana", _fp(2, a, 0.01), 0.9, "m", now=1001.0)        # very similar -> remembered
    assert not FAM.remembered("dana", _fp(3), 0.9, "m", now=1001.0)             # a different sound
    assert not FAM.remembered("dana", a, FAM.SAFETY_FLOOR, "m", now=1001.0)     # clearly stronger -> always alerts
    assert not FAM.remembered("dana", a, 0.9, "other-model", now=1001.0)        # another encoder = another space
    assert not FAM.remembered("eli", a, 0.9, "m", now=1001.0)                   # per user
    old = 1000.0 + (FAM.MAX_AGE_DAYS + 1) * 86400
    assert not FAM.remembered("dana", a, 0.9, "m", now=old)                     # expires
    FAM.clear("dana")
    assert FAM.count("dana") == 0 and not FAM.remembered("dana", a, 0.9, "m", now=1001.0)


def test_stored_encrypted_capped_and_without_audio(temp_env):
    for i in range(FAM.MAX_ITEMS + 30):
        FAM.add("dana", [_fp(i)], "m", now=1000.0 + i)
    assert FAM.count("dana") == FAM.MAX_ITEMS
    raw = incident_store.get_setting("dana", FAM.KEY)
    plain = storage.unprotect_text(raw)
    if storage.HAS_DPAPI:
        assert raw != plain                                                     # encrypted at rest
    assert set(__import__("json").loads(plain)["items"][0]) == {"ts", "model", "fp"}   # fingerprint only


def test_unreadable_memory_never_hides_an_alert(temp_env):
    incident_store.set_setting("dana", FAM.KEY, "not json")
    assert not FAM.remembered("dana", _fp(1), 0.9, "m") and FAM.count("dana") == 0


def test_false_alarm_teaches_the_listener_and_strong_sounds_still_alert(temp_env):
    a = _fp(1)
    holder = {"sd": _sd(a)}
    mon, shown = _mon("dana", holder)
    assert [k for k, *_ in mon.process(_audio(), now=0)] == ["new"]
    alert = shown[0]
    assert "_fps" not in alert and "fingerprint" not in str(alert["meta"])      # nothing extra in the log
    HA.record_response("dana", alert, "false_alarm")
    mon.manager.close(alert, "false_alarm")
    assert mon.forget_alert(alert, True) == 1 and FAM.count("dana") == 1
    later, _ = _mon("dana", {"sd": _sd(_fp(2, a, 0.01))})                       # later (a new session: no cooldown)
    assert later.process(_audio(), now=0) == [] and later.stats["remembered_false_alarm"] == 1
    strong, _ = _mon("dana", {"sd": _sd(_fp(2, a, 0.01), score=FAM.SAFETY_FLOOR + 0.1)})   # same sound, much stronger
    assert [k for k, *_ in strong.process(_audio(), now=0)] == ["new"]
    holder["sd"] = _sd(_fp(9))                                                   # a different sound
    mon2, shown2 = _mon("dana", holder)
    assert [k for k, *_ in mon2.process(_audio(), now=0)] == ["new"]


def test_dismiss_or_switch_off_does_not_teach(temp_env):
    a = _fp(1)
    mon, shown = _mon("dana", {"sd": _sd(a)})
    mon.process(_audio(), now=0)
    assert mon.forget_alert(shown[0], False) == 0 and FAM.count("dana") == 0    # "dismiss" / other answers
    off, shown_off = _mon("eli", {"sd": _sd(a)}, prefs={"danger_sound_memory": False})
    off.process(_audio(), now=0)
    assert off.forget_alert(shown_off[0], True) == 0 and FAM.count("eli") == 0
    FAM.add("eli", [a], "clap-test")
    off2, shown_off2 = _mon("eli", {"sd": _sd(a)}, prefs={"danger_sound_memory": False})
    assert [k for k, *_ in off2.process(_audio(), now=0)] == ["new"]             # switch off -> memory not used


def test_yamnet_fallback_has_no_memory(temp_env):
    sd = _sd(None)
    sd.pop("fingerprint"), sd.pop("score")
    mon, shown = _mon("dana", {"sd": sd})
    assert [k for k, *_ in mon.process(_audio(), now=0)] == ["new"]
    assert mon.forget_alert(shown[0], True) == 0 and FAM.count("dana") == 0


def test_defaults_and_saved_pref(temp_env):
    assert HA.DEFAULTS["danger_sound_memory"] is True
