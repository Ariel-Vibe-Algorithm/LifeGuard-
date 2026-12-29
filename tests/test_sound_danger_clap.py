# -*- coding: utf-8 -*-
"""sound_danger with the CLAP + SVM model: windowing, front end, scoring, area rule, fallback, shipped files.
The encoder is replaced by a fake session where onnxruntime is not needed; the last tests run the real one if installed."""
import json
import math
import os

import numpy as np
import pytest

import sound_danger as SD

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _reset():
    SD._reset_for_tests()
    yield
    SD._reset_for_tests()


class FakeSession:
    """Embeds a window as [its mean level, 0, ...]: louder window -> higher score with the head below."""
    def __init__(self):
        self.calls = 0

    def run(self, _out, feeds):
        self.calls += 1
        f = feeds["features"]
        assert f.shape == (1, 1, 1001, 64) and f.dtype == np.float32
        e = np.zeros((1, 768), np.float32)
        e[0, 0] = (float(f.mean()) + 100.0) / 50.0           # dB mean, > 0 for any real level
        return [e, np.zeros((1, 512), np.float32)]


def _fake_model(monkeypatch, platt=(1.0, 0.0), check=0.0, high=2.0):
    sv = np.zeros((1, 768))
    info = {"kind": "clap_svm", "version": "clap_test", "platt": list(platt),
            "base_threshold": 1 / (1 + math.exp(-(platt[0] * check + platt[1]))),
            "high_threshold": 1 / (1 + math.exp(-(platt[0] * high + platt[1])))}
    sess = FakeSession()
    # score = x0 with a linear-ish head: one support vector at 0, tiny gamma -> exp(-g d2) ~ 1 - g d2
    model = {"session": sess, "sv": sv, "sv2": np.zeros(1), "dual": np.array([-1.0 / 1e-6]), "b": 1.0 / 1e-6,
             "gamma": 1e-6, "mu": np.zeros(768), "sd": np.ones(768), "platt": tuple(platt)}
    monkeypatch.setattr(SD, "_load_clap", lambda: (model, info))
    return sess


def test_windows_follow_the_listener():
    w = SD.WIN
    assert [len(x) for x in SD.windows(np.zeros(w * 2 + w // 2))] == [w, w, w // 2]      # half a window is kept
    assert [len(x) for x in SD.windows(np.zeros(w * 2 + w // 2 - 1))] == [w, w]           # shorter: dropped
    assert [len(x) for x in SD.windows(np.zeros(w // 4))] == [w // 4]                    # the only one: kept
    assert SD.windows(np.zeros(0)) == []


def test_front_end_shape_and_repeat_pad():
    rng = np.random.default_rng(0)
    w = rng.standard_normal(SD.WIN).astype(np.float32) * 0.1
    f = SD.clap_features(w)
    assert f.shape == (1, 1, 1001, 64) and f.dtype == np.float32 and np.isfinite(f).all()
    # the 1.5 s window is repeated to fill 10 s (repeatpad), so 1.5 s later the spectrum repeats
    assert np.allclose(f[0, 0, 200], f[0, 0, 200 + 150], atol=1e-3)


def test_clap_model_is_used_first_and_scores_the_strongest_window(monkeypatch):
    sess = _fake_model(monkeypatch)
    rng = np.random.default_rng(0)
    quiet = (rng.standard_normal(SD.WIN) * 0.001).astype(np.float32)
    loud = (rng.standard_normal(SD.WIN) * 0.5).astype(np.float32)
    r_q = SD.assess(None, quiet)
    r = SD.assess(None, np.r_[quiet, loud, quiet])
    assert SD.status()["kind"] == "clap_svm" and r["model"] == "clap_test"
    assert sess.calls == 4                                     # 1 window, then 3 windows
    assert r["probability"] > r_q["probability"]               # the loud window decides


def test_clap_needs_audio_not_yamnet(monkeypatch):
    _fake_model(monkeypatch)
    assert SD.assess(np.zeros((3, 1024)), None) is None        # no audio -> no invented detection
    assert SD.assess(None, np.zeros(0, np.float32)) is None
    assert SD.assess(None, np.full(SD.WIN, 0.1, np.float32)) is not None   # YAMNet embeddings not needed


def test_area_rule_lowers_the_clap_threshold_and_unknown_is_base(monkeypatch):
    _fake_model(monkeypatch, check=0.0)
    x = np.full(SD.WIN, 0.05, np.float32)
    base = SD.assess(None, x)
    risky = SD.assess(None, x, area_ratio=3.0)
    assert SD.assess(None, x, area_ratio=None)["threshold"] == base["threshold"]
    assert SD.assess(None, x, area_ratio=0.2)["threshold"] == base["threshold"]          # quiet area: never less sensitive
    assert risky["threshold"] < base["threshold"] and risky["area_tier"] == "high"
    want = 1 / (1 + math.exp(-(math.log(base["base_threshold"] / (1 - base["base_threshold"])) - math.log(3.0))))
    assert risky["threshold"] == pytest.approx(want, abs=1e-4)


def test_levels_and_points(monkeypatch):
    _fake_model(monkeypatch, platt=(1.0, 0.0), check=-100.0, high=100.0)
    r = SD.assess(None, np.full(SD.WIN, 0.05, np.float32))
    assert r["level"] == "check" and r["points"] == 1 and r["detected"] and r["reasons"]


def test_without_onnxruntime_the_yamnet_model_is_used(monkeypatch, tmp_path):
    def no_ort():
        raise ImportError("No module named 'onnxruntime'")
    monkeypatch.setattr(SD, "_load_clap", no_ort)
    info = {"kind": "logreg", "version": "yam", "base_threshold": 0.5, "high_threshold": 0.9}
    p = tmp_path / "sd.npz"
    np.savez(p, info=np.array([json.dumps(info)]), mean=np.zeros(2048), scale=np.ones(2048), coef=np.zeros(2048),
             intercept=np.array([0.0]))
    monkeypatch.setattr(SD, "MODEL_PATH", str(p))
    r = SD.assess(np.ones((3, 1024), np.float32), np.zeros(SD.WIN, np.float32))
    assert r["model"] == "yam"
    assert "onnxruntime" in SD.status()["clap_unavailable_reason"]


# ------------------------------------------------------------------ the shipped files
def test_shipped_head_matches_the_preregistered_test():
    if not os.path.exists(SD.CLAP_HEAD_PATH):
        pytest.skip("models/sound_danger_clap.npz not in this checkout")
    d = np.load(SD.CLAP_HEAD_PATH)
    info = json.loads(str(d["info"][0]))
    res = json.load(open(os.path.join(REPO, "m3", "clap_final", "RESULT.json"), encoding="utf-8"))
    pre = json.load(open(os.path.join(REPO, "m3", "clap_final", "PREREG.json"), encoding="utf-8"))
    exp = json.load(open(os.path.join(REPO, "m3", "clap_export.json"), encoding="utf-8"))
    assert info["score_check"] == res["threshold"] == pre["threshold"]      # the threshold the one-shot test judged
    assert info["head_sha256"] == pre["model_sha256"]
    assert info["score_check"] < info["score_high"]
    a, b = info["platt"]
    assert a > 0 and info["base_threshold"] == pytest.approx(1 / (1 + math.exp(-(a * info["score_check"] + b))))
    assert exp["high"]["fa_per_hour"] <= exp["fa_cap_per_hour_from_m3_lr"]
    assert d["sv"].shape[1] == 768 and len(d["dual"]) == len(d["sv"])


def test_real_encoder_runs_locally_if_installed():
    pytest.importorskip("onnxruntime")
    if not os.path.exists(SD.CLAP_ONNX_PATH):
        pytest.skip("models/clap_audio.onnx not in this checkout")
    assert SD.load() and SD.status()["kind"] == "clap_svm"
    rng = np.random.default_rng(0)
    x = (rng.standard_normal(SD.WIN * 2) * 0.05).astype(np.float32)
    r1, r2 = SD.assess(None, x), SD.assess(None, x)
    assert r1["probability"] == r2["probability"] and 0.0 <= r1["probability"] <= 1.0
    assert r1["level"] in ("none", "check", "high")
