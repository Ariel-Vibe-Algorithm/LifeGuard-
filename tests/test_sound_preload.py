# -*- coding: utf-8 -*-
"""The sound models load once in the background when the app opens, and nobody sees them half-loaded."""
import threading
import time
from unittest import mock

import numpy as np
import pytest

import audio_intel
import sound_danger
from load_once import locked


def _together(fn, n=4):
    out, threads = [], []
    for _ in range(n):
        threads.append(threading.Thread(target=lambda: out.append(fn())))
        threads[-1].start()
        time.sleep(0.02)
    for t in threads:
        t.join(10)
    return out


def test_a_second_caller_waits_for_the_loader():
    state, runs = {"loaded": False, "model": None}, []

    @locked
    def load():
        if state["loaded"]:
            return state["model"]
        state["loaded"] = True
        runs.append(1)
        time.sleep(0.2)
        state["model"] = "ready"
        return state["model"]
    assert _together(load) == ["ready"] * 4 and len(runs) == 1


def test_the_sound_danger_model_is_never_seen_half_loaded(monkeypatch):
    def slow():
        time.sleep(0.2)
        return {"m": 1}, {"kind": "clap_svm"}
    monkeypatch.setattr(sound_danger, "_STATE", {"loaded": False, "model": None, "info": None, "error": None})
    monkeypatch.setattr(sound_danger, "_load_clap", slow)
    assert _together(sound_danger.load) == [True] * 4


def test_one_yamnet_is_never_used_by_two_threads_at_once():
    from research_tools.yamnet_detector import Yamnet
    busy, overlaps = [], []

    class Interpreter:
        def resize_tensor_input(self, *a): pass
        def allocate_tensors(self): pass
        def set_tensor(self, *a): pass

        def invoke(self):
            overlaps.append(len(busy))
            busy.append(1)
            time.sleep(0.02)
            busy.pop()

        def get_tensor(self, i): return np.zeros((1, 1))
    y = Yamnet.__new__(Yamnet)
    y.it, y.inp, y.out_scores, y.out_emb, y._len, y._lock = Interpreter(), 0, 0, 1, None, threading.Lock()
    threads = [threading.Thread(target=y._run, args=(np.zeros(100 + i),)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert overlaps == [0] * 5


def test_preload_runs_the_real_analysis_once_and_never_raises():
    with mock.patch.object(audio_intel, "analyze", return_value={"events": []}) as run:
        assert audio_intel.preload() is True
    x, sr = run.call_args[0]
    assert sr == 16000 and audio_intel.quality(x, sr)["status"] == "ok"      # digital silence would skip the models
    with mock.patch.object(audio_intel, "analyze", return_value=None):
        assert audio_intel.preload() is False
    with mock.patch.object(audio_intel, "analyze", side_effect=RuntimeError):
        assert audio_intel.preload() is False


def test_the_app_starts_loading_before_the_login(monkeypatch):
    main = pytest.importorskip("main")
    started = threading.Event()
    root = mock.MagicMock()
    root.after.side_effect = lambda ms, fn: fn()
    monkeypatch.setattr(main.sys, "argv", ["main.py"])
    monkeypatch.setattr(main.tk, "Tk", lambda: root)
    monkeypatch.setattr(main, "_preload_sound_models", started.set)
    monkeypatch.setattr(main, "LoginWindow", lambda r, cb: None)
    monkeypatch.setattr(main.agent_bridge, "register_protocol", lambda: None)
    monkeypatch.setattr(main, "T", mock.MagicMock())
    main.main()
    assert started.wait(5) and root.mainloop.called


def test_analysis_runs_right_after_a_real_preload():
    if not audio_intel.preload():
        pytest.skip("the sound models are not available here")
    x = (0.05 * np.random.default_rng(1).standard_normal(48000)).astype("float32")
    reports = _together(lambda: audio_intel.analyze(x, 16000))
    assert len(reports) == 4 and all(r and r["category_scores"] for r in reports)
