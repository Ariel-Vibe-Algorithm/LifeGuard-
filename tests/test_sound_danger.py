# -*- coding: utf-8 -*-
"""sound_danger (area-aware sound detector) + area_risk: the sensitivity rule and the safety properties."""
import json
import math

import numpy as np
import pytest

import area_risk
import sound_danger as SD


@pytest.fixture(autouse=True)
def _reset():
    SD._reset_for_tests()
    area_risk._reset_for_tests()
    yield
    SD._reset_for_tests()
    area_risk._reset_for_tests()


# ------------------------------------------------------------------ the sensitivity rule
def test_unknown_area_keeps_base_threshold():
    assert SD.threshold(0.5, None) == pytest.approx(0.5)
    assert SD.area_tier(None) == "unknown"


def test_low_crime_area_never_less_sensitive_than_base():
    assert SD.threshold(0.5, 0.3) == pytest.approx(0.5)
    assert SD.threshold(0.5, 1.0) == pytest.approx(0.5)


def test_riskier_area_lowers_threshold_monotonically():
    ts = [SD.threshold(0.5, r) for r in (1.0, 1.5, 2.0, 2.5, 3.0)]
    assert all(a > b for a, b in zip(ts, ts[1:]))


def test_twice_the_median_halves_the_odds_threshold():
    t = SD.threshold(0.5, 2.0)                      # odds 1 -> 1/2 -> p = 1/3
    assert t == pytest.approx(1 / 3)


def test_shift_is_capped():
    assert SD.threshold(0.5, 10.0) == pytest.approx(SD.threshold(0.5, SD.RATIO_CAP))
    assert SD.area_shift(10.0) == pytest.approx(math.log(SD.RATIO_CAP))


def test_tiers():
    assert [SD.area_tier(r) for r in (0.8, 1.6, 2.0, 5)] == ["normal", "elevated", "high", "high"]


# ------------------------------------------------------------------ features and models
def _emb(n=4, val=0.0):
    return np.full((n, 1024), val, np.float32)


def test_clip_features_are_mean_and_max_without_loudness():
    e = np.zeros((3, 1024), np.float32)
    e[1, 0] = 3.0
    f = SD.clip_features(e, np.ones(32000, np.float32))
    assert f.shape == (2048,) and f[0] == pytest.approx(1.0) and f[1024] == pytest.approx(3.0)
    assert np.array_equal(f, SD.clip_features(e, np.zeros(32000, np.float32) + 0.001))   # volume does not matter


def _write_logreg(tmp_path, w_mean=1.0, intercept=0.0, base=0.5, high=0.9):
    coef = np.zeros(2048)
    coef[0] = w_mean                                  # only the first mean-embedding dimension matters
    info = {"kind": "logreg", "version": "test", "base_threshold": base, "high_threshold": high}
    p = tmp_path / "sd.npz"
    np.savez(p, info=np.array([json.dumps(info)]), mean=np.zeros(2048), scale=np.ones(2048), coef=coef,
             intercept=np.array([intercept]))
    return str(p)


def test_no_model_means_no_detection(tmp_path, monkeypatch):
    monkeypatch.setattr(SD, "MODEL_PATH", str(tmp_path / "missing.npz"))
    assert SD.assess(_emb(), np.zeros(16000, np.float32)) is None


def test_same_sound_detected_only_in_riskier_area(tmp_path, monkeypatch):
    monkeypatch.setattr(SD, "MODEL_PATH", _write_logreg(tmp_path))
    z = math.log(0.4 / 0.6)                              # model probability 0.40
    e = _emb(val=z)
    x = np.zeros(16000, np.float32)
    normal = SD.assess(e, x, area_ratio=None)
    risky = SD.assess(e, x, area_ratio=2.0)               # threshold 1/3
    assert normal["probability"] == pytest.approx(0.4, abs=1e-3)
    assert not normal["detected"] and normal["level"] == "none" and normal["points"] == 0
    assert risky["detected"] and risky["level"] == "check" and risky["points"] == 1
    assert risky["area_tier"] == "high" and any("הרגישות" in r for r in risky["reasons"])


def test_high_level_also_follows_area(tmp_path, monkeypatch):
    monkeypatch.setattr(SD, "MODEL_PATH", _write_logreg(tmp_path, high=0.9))
    e = _emb(val=math.log(0.85 / 0.15))                   # 0.85: below 0.9, above the area-shifted high threshold
    assert SD.assess(e, np.zeros(16000, np.float32), None)["level"] == "check"
    assert SD.assess(e, np.zeros(16000, np.float32), 3.0)["level"] == "high"


def test_forest_format(tmp_path, monkeypatch):
    # one stump: feature 0 <= 0 -> leaf p=0.1, else p=0.9
    info = {"kind": "forest", "version": "t", "base_threshold": 0.5, "high_threshold": 0.95}
    p = tmp_path / "f.npz"
    np.savez(p, info=np.array([json.dumps(info)]), feature=np.array([0, -2, -2]), threshold=np.array([0.0, 0, 0]),
             left=np.array([1, -1, -1]), right=np.array([2, -1, -1]), value=np.array([0.5, 0.1, 0.9]),
             roots=np.array([0]))
    monkeypatch.setattr(SD, "MODEL_PATH", str(p))
    assert SD.assess(_emb(val=1.0), np.zeros(16000, np.float32))["probability"] == pytest.approx(0.9)
    SD._reset_for_tests()
    assert SD.assess(_emb(val=-1.0), np.zeros(16000, np.float32))["probability"] == pytest.approx(0.1)


def test_multiclass_format_sums_the_danger_types(tmp_path, monkeypatch):
    # 3 sound types (0 = clap, 1 = scream, 2 = blow); head 0 on sqrt features, head 1 on raw features.
    # Only feature 0 matters. f0 = 4 -> head 0 sees 2, head 1 sees 4.
    info = {"kind": "multiclass", "version": "t", "n_heads": 2, "base_threshold": 0.5, "high_threshold": 0.9}
    W = np.zeros((SD.N_FEATURES, 3)); W[0] = [0.0, 1.0, 0.0]
    p = tmp_path / "m.npz"
    np.savez(p, info=np.array([json.dumps(info)]), danger_idx=np.array([1, 2]), power=np.array([0.5, 1.0]),
             W0=W, b0=np.zeros(3), W1=W, b1=np.array([0.0, 0.0, -100.0]))
    monkeypatch.setattr(SD, "MODEL_PATH", str(p))
    emb = np.zeros((3, 1024), np.float32); emb[:, 0] = 4.0           # mean = max = 4 -> feature 0 = 4
    e2, e4 = np.exp(2.0), np.exp(4.0)
    want = 0.5 * ((e2 + 1) / (e2 + 2)) + 0.5 * (e4 / (e4 + 1))        # head 1: blow suppressed by its bias
    assert SD.assess(emb, None)["probability"] == pytest.approx(want, abs=1e-4)


def test_shipped_model_loads_if_present():
    import os
    if not os.path.exists(SD.MODEL_PATH):
        pytest.skip("models/sound_danger.npz not built")
    assert SD.load()
    s = SD.status()
    assert s["available"] and 0 < s["base_threshold"] <= s["high_threshold"] < 1


# ------------------------------------------------------------------ area_risk
class _Grid:
    def __init__(self, ratio):
        self.ratio = ratio

    def area_context(self, lat, lon):
        return None if self.ratio is None else {"eb_ratio": self.ratio}


def test_area_ratio_from_grid_and_cache():
    r = area_risk.ratio_at({"lat": 32.0, "lon": 34.8}, grid=_Grid(2.4), now=1000.0)
    assert r == pytest.approx(2.4)
    assert area_risk.current_ratio(now=1000.0 + 60) == pytest.approx(2.4)
    assert area_risk.current_ratio(now=1000.0 + area_risk.LAST_MAX_AGE_S + 1) is None   # stale -> base


def test_area_unknown_is_none_not_safe():
    assert area_risk.ratio_at(None, grid=_Grid(2.0)) is None
    assert area_risk.ratio_at({"lat": 32.0, "lon": 34.8}, grid=_Grid(None)) is None


# ------------------------------------------------------------------ in the risk assessment
def test_sound_model_alone_in_risky_area_is_medium_never_auto_sos():
    from unittest import mock
    import risk_module
    import sensor_module
    sd = {"model": "t", "probability": 0.95, "threshold": 0.25, "base_threshold": 0.5, "high_threshold": 0.73,
          "area_ratio": 3.0, "area_tier": "high", "detected": True, "level": "high", "points": 3,
          "reasons": ["המודל הקולי זיהה צליל שדומה לצרחה או למכה"]}
    report = {"engine": "audio_intel_v1", "model_version": "hazard_audio_v1", "quality": {"status": "ok"},
              "events": [], "suspected_unvalidated": [], "top": [], "distress": None, "sound_danger": sd,
              "danger_probability": None}
    sensor_module.clear_sensor_signals()
    seen = {}
    with mock.patch.object(risk_module, "record_audio", lambda *a, **k: (np.full(32000, 0.05, np.float32), 16000)), \
         mock.patch.object(risk_module, "analyze_audio_events",
                           lambda a, sr, log=None, area_ratio=None: seen.update(r=area_ratio) or report), \
         mock.patch.object(risk_module, "classify_distress_audio", return_value=None), \
         mock.patch.object(risk_module, "detect_dangerous_keywords", return_value=[]), \
         mock.patch.object(area_risk, "ratio_at", lambda loc, **k: 3.0):
        res = risk_module.assess_risk(sensor_signals=[], location={"lat": 32.0, "lon": 34.8})
    assert seen["r"] == 3.0                                   # the area reaches the sound model
    assert res["level"] == "MEDIUM" and not res["automatic_sos_eligible"]
    assert res["independent_sources"] == ["acoustic_anomaly"]
    assert any("צרחה או למכה" in r for r in res["reasons"])


def test_bad_area_data_is_unknown_not_detection_off():
    for bad in (float("nan"), float("inf"), float("-inf")):
        assert SD.threshold(0.5, bad) == pytest.approx(0.5)
        assert SD.area_tier(bad) == "unknown"


def test_area_lookup_clears_old_area_and_rejects_nan():
    area_risk.ratio_at({"lat": 32.0, "lon": 34.8}, grid=_Grid(2.5), now=1000.0)
    assert area_risk.ratio_at({"lat": 31.0, "lon": 34.7}, grid=_Grid(None), now=1010.0) is None
    assert area_risk.current_ratio(now=1011.0) is None                # moved to an area without data
    assert area_risk.ratio_at({"lat": 32.0, "lon": 34.8}, grid=_Grid(float("nan")), now=1020.0) is None


def _assess_with(sd, rms):
    from unittest import mock
    import risk_module
    import sensor_module
    report = {"engine": "audio_intel_v1", "model_version": "hazard_audio_v1", "quality": {"status": "ok"},
              "events": [], "suspected_unvalidated": [], "top": [], "distress": None, "sound_danger": sd,
              "danger_probability": None}
    sensor_module.clear_sensor_signals()
    with mock.patch.object(risk_module, "record_audio", lambda *a, **k: (np.full(32000, rms, np.float32), 16000)), \
         mock.patch.object(risk_module, "analyze_audio_events", return_value=report), \
         mock.patch.object(risk_module, "classify_distress_audio", return_value=None), \
         mock.patch.object(risk_module, "detect_dangerous_keywords", return_value=[]), \
         mock.patch.object(area_risk, "ratio_at", lambda loc, **k: 3.0):
        return risk_module.assess_risk(sensor_signals=[], location=None)


def test_check_level_plus_loud_noise_stays_low():
    import config
    sd = {"detected": True, "level": "check", "points": SD.POINTS["check"], "reasons": [], "probability": 0.3}
    res = _assess_with(sd, rms=config.LOUD_NOISE_RMS_THRESHOLD + 0.1)
    assert res["level"] == "LOW" and not res["automatic_sos_eligible"]


def test_model_for_other_features_is_refused(tmp_path, monkeypatch):
    info = {"kind": "logreg", "version": "old", "base_threshold": 0.5, "high_threshold": 0.9, "n_features": 2050}
    p = tmp_path / "old.npz"
    np.savez(p, info=np.array([json.dumps(info)]), mean=np.zeros(2050), scale=np.ones(2050), coef=np.zeros(2050),
             intercept=np.array([0.0]))
    monkeypatch.setattr(SD, "MODEL_PATH", str(p))
    assert SD.assess(_emb(), np.zeros(16000, np.float32)) is None and not SD.status()["available"]
