# -*- coding: utf-8 -*-
"""
build_clap_phone.py - the CLAP sound-danger model for the phone (Android + PWA), from the desktop model. No new numbers:
everything is read from models/sound_danger_clap.npz and computed by sound_danger.py itself.

Writes
  models/clap_head.json  - kind, version, thresholds, Platt, gamma, b, the front end's constants, the 16->48 kHz FIR
                           (scipy.signal.resample_poly's own filter) and the byte layout of clap_head.bin
  models/clap_head.bin   - little-endian float32: mu (768), sd (768), dual (n_sv), sv (n_sv x 768), mel_fb (513 x 64)
  tests/web_e2e/fixtures/clap_parity.json - fixed synthetic 16 kHz clips -> sound_danger's windows, log-mel features,
                           encoder embeddings (onnxruntime, models/clap_audio.onnx), window scores, assess() for area
                           ratios None / 1.7 / 2.5, and a score sweep through probability / threshold / level.
Android (ClapSoundDanger.kt) and the PWA (clap_engine.js) must reproduce the fixture.

Run with a python that has scipy + onnxruntime (the desktop app's):  python tools/build_clap_phone.py
"""
import base64
import hashlib
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sound_danger as SD  # noqa: E402

HEAD_JSON = os.path.join(ROOT, "models", "clap_head.json")
HEAD_BIN = os.path.join(ROOT, "models", "clap_head.bin")
FIX = os.path.join(ROOT, "tests", "web_e2e", "fixtures", "clap_parity.json")


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a, dtype="<f4").tobytes()).decode("ascii")


def resample_fir():
    """scipy.signal.resample_poly(x, 3, 1)'s filter, as scipy builds it (window=('kaiser', 5.0))."""
    from scipy.signal import firwin
    up, down = 3, 1
    max_rate = max(up, down)
    half_len = 10 * max_rate
    h = firwin(2 * half_len + 1, 1.0 / max_rate, window=("kaiser", 5.0)) * up
    return h, half_len


def check_fir(h, half_len):
    """The phone's resampler (zero-stuff by 3, FIR, drop half_len) == scipy's resample_poly on random input."""
    from scipy.signal import resample_poly
    x = np.random.default_rng(7).standard_normal(4001)
    ref = resample_poly(x, 3, 1)
    up = np.zeros(3 * len(x))
    up[::3] = x
    y = np.convolve(up, h)[half_len:half_len + 3 * len(x)]
    err = float(np.abs(y - ref).max())
    assert err < 1e-9, err
    return err


def write_head():
    d = np.load(SD.CLAP_HEAD_PATH, allow_pickle=False)
    info = json.loads(str(d["info"][0]))
    assert info["kind"] == "clap_svm"
    h, half_len = resample_fir()
    fir_err = check_fir(h, half_len)
    fb = SD._mel_fb()
    parts = [("mu", d["mu"]), ("sd", d["sd"]), ("dual", d["dual"]), ("sv", d["sv"]), ("mel_fb", fb)]
    layout, off, blobs = [], 0, []
    for name, a in parts:
        a = np.ascontiguousarray(a, dtype="<f4")
        layout.append({"name": name, "offset": off, "shape": list(a.shape)})
        off += a.size
        blobs.append(a.tobytes())
    data = b"".join(blobs)
    with open(HEAD_BIN, "wb") as fh:
        fh.write(data)
    with open(SD.CLAP_ONNX_PATH, "rb") as fh:
        onnx_sha = hashlib.sha256(fh.read()).hexdigest()
    head = {
        "kind": "clap_svm", "version": info["version"], "source": "models/sound_danger_clap.npz (tools/build_clap_phone.py)",
        "head_npz_sha256": info["head_sha256"], "onnx": "clap_audio.onnx", "onnx_sha256": onnx_sha,
        "bin": "clap_head.bin", "bin_sha256": hashlib.sha256(data).hexdigest(), "layout": layout,
        "gamma": float(d["gamma"]), "b": float(d["b"]), "platt": info["platt"],
        "base_threshold": info["base_threshold"], "high_threshold": info["high_threshold"],
        "score_check": info["score_check"], "score_high": info["score_high"],
        "ratio_cap": SD.RATIO_CAP, "tier_limits": [list(t) for t in SD.TIER_LIMITS], "points": SD.POINTS,
        "front_end": {"sr_in": SD.SR_IN, "window": SD.WIN, "sr": SD.SR48, "n_fft": SD.NFFT, "hop": SD.HOP,
                      "n_mels": SD.NMEL, "fmin": SD.FMIN, "fmax": SD.FMAX, "max_samples": SD.MAXS,
                      "resample_up": 3, "fir_half_len": half_len, "fir": [float(v) for v in h],
                      "fir_check_max_err": fir_err,
                      "steps": "16k -> 48k (zero-stuff x3, FIR, drop fir_half_len), repeat whole copies to 10 s then "
                               "zero-pad, reflect-pad n_fft/2, periodic Hann, |rfft|^2 @ mel_fb, 10*log10(max(., 1e-10))"},
        "input_name": "features", "input_shape": [1, 1, 1001, 64],
    }
    with open(HEAD_JSON, "w", encoding="utf-8") as fh:
        json.dump(head, fh, ensure_ascii=False, indent=1)
    return head


def clips():
    rng = np.random.default_rng(2026)
    t = lambda s: np.arange(int(16000 * s)) / 16000.0                                   # noqa: E731
    a = 0.3 * np.sin(2 * np.pi * (300 + 900 * t(1.5)) * t(1.5)) + 0.05 * rng.standard_normal(len(t(1.5)))
    b = np.concatenate([0.2 * rng.standard_normal(16000), 0.6 * np.sign(np.sin(2 * np.pi * 7 * t(1.0))) *
                        np.sin(2 * np.pi * 1200 * t(1.0)), 0.02 * rng.standard_normal(int(16000 * 1.2))])
    c = 0.4 * np.sin(2 * np.pi * 2500 * t(0.9)) * np.exp(-3 * t(0.9))
    return {"chirp_noise_1p5s": a, "noise_burst_quiet_3p2s": b, "decay_tone_0p9s": c}


def write_fixture():
    assert SD.load() and SD._STATE["info"]["kind"] == "clap_svm", SD._STATE
    m = SD._STATE["model"]
    out = {"generated_by": "tools/build_clap_phone.py", "clips": {}}
    for name, x in clips().items():
        x = x.astype(np.float32)
        ws = SD.windows(x)
        feats = [SD.clap_features(w)[0, 0] for w in ws]
        embs = [m["session"].run(None, {"features": f[None, None]})[0][0] for f in feats]
        scores, _ = SD.window_details(x)
        out["clips"][name] = {
            "x16": b64(x), "n": int(len(x)), "window_sizes": [int(len(w)) for w in ws],
            "features": [b64(f) for f in feats], "embeddings": [b64(e) for e in embs],
            "scores": [float(s) for s in scores],
            "assess": {str(r): {k: v for k, v in SD.assess(None, x, r).items() if k not in ("fingerprint", "reasons")}
                       for r in (None, 1.7, 2.5)},
        }
    info = SD._STATE["info"]
    a, b = m["platt"]
    sweep = []
    for s in np.linspace(-2.0, 2.0, 41):
        p = SD._sigmoid(a * float(s) + b)
        row = {"score": float(s), "probability": p}
        for r in (None, 1.2, 1.7, 2.5, 9.0):
            t, th = SD.threshold(info["base_threshold"], r), SD.threshold(info["high_threshold"], r)
            row[str(r)] = {"threshold": t, "high_threshold": th, "tier": SD.area_tier(r),
                           "level": "high" if p >= th else ("check" if p >= t else "none")}
        sweep.append(row)
    out["sweep"] = sweep
    with open(FIX, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    return out


if __name__ == "__main__":
    h = write_head()
    print("wrote", HEAD_JSON, "and", HEAD_BIN, f"({os.path.getsize(HEAD_BIN) / 1e6:.1f} MB, FIR err {h['front_end']['fir_check_max_err']:.1e})")
    f = write_fixture()
    for k, c in f["clips"].items():
        print(f"  {k:24s} windows={c['window_sizes']} scores={[round(s, 3) for s in c['scores']]} "
              f"level={c['assess']['None']['level']}")
    print("wrote", FIX, f"({os.path.getsize(FIX) / 1e6:.1f} MB)")
