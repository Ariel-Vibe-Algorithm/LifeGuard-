# -*- coding: utf-8 -*-
"""
sound_danger.py - "is there danger in the sound around me?", with sensitivity that follows the area's risk.

Sound first: a model trained on the Freesound API collection (m3/compare_audio_models.py) tells a scream or a blow
apart from everyday sounds that sound alike (laughter, children, cheering, clapping, drums, door slam, sports,
kitchen). Input = the YAMNet embeddings audio_intel already computes, mean + max (no second YAMNet pass). No loudness
feature on purpose: it added nothing in cross-validation and would tie the decision to microphone gain and distance.

Then the area: the riskier the area, the less acoustic evidence is needed before LifeGuard asks "are you OK?".
Bayes in one line: an area with twice the city's crime rate has (roughly) twice the prior odds of a real incident,
so the decision threshold on the model's odds is divided by that ratio:

    logit(threshold) = logit(base_threshold) - log(clamp(area_ratio, 1, RATIO_CAP))

- area_ratio None (unknown area / no data / no location) -> base threshold. Unknown is never treated as safe.
- area_ratio < 1 -> still the base threshold: a quiet area never makes the detector *less* sensitive.
- RATIO_CAP bounds the shift, so a single extreme area cannot turn every noise into an alert.

Two models, the better one first (both run on the device; no audio leaves it):
- CLAP + SVM (kind "clap_svm", since 21.12.2026): the CLAP audio encoder (models/clap_audio.onnx, run by onnxruntime)
  turns each 1.5 s window into 768 numbers, and an RBF-SVM (models/sound_danger_clap.npz) scores them. The event score
  is the strongest window. One preregistered test on new recordings: 95.4% of dangers caught at "check", 18.7% of
  normal sounds flagged (m3/clap_final/). Thresholds and calibration: m3/export_clap_model.py.
- The YAMNet 10-sound-type model (models/sound_danger.npz), when onnxruntime or the CLAP files are missing.

What it never does: start SOS on its own. A detection is one piece of acoustic evidence (the same microphone as the
other audio detectors), which opens the "are you OK?" check / a hazard popup; risk_module still needs an independent
source (keywords, motion, wearable, retrigger) for anything automatic.
"""
import json
import math
import os

import numpy as np

from load_once import locked

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "models", "sound_danger.npz")
CLAP_HEAD_PATH = os.path.join(HERE, "models", "sound_danger_clap.npz")
CLAP_ONNX_PATH = os.path.join(HERE, "models", "clap_audio.onnx")
SR_IN = 16000
WIN = int(1.5 * SR_IN)                  # hazard_monitor.WINDOW_S: the model was trained and tested on these windows
# CLAP front end (HF ClapFeatureExtractor, "repeatpad" to 10 s at 48 kHz, slaney mel); numpy copy validated against it
SR48, NFFT, HOP, NMEL, FMIN, FMAX, MAXS = 48000, 1024, 480, 64, 50.0, 14000.0, 480000
N_FEATURES = 2048
RATIO_CAP = 3.0
TIER_LIMITS = ((2.0, "high"), (1.5, "elevated"))
TIER_HE = {"unknown": "אין נתוני אזור", "normal": "אזור רגיל", "elevated": "אזור עם פשיעה גבוהה מהחציון",
           "high": "אזור עם פשיעה פי 2 ומעלה מהחציון העירוני"}
# "check" = 1: even with loud noise (1) it stays below RISK_THRESHOLD_MEDIUM (3), so the more sensitive level never
# shortens the SOS countdown on its own (one microphone). "check" is set so 85% of danger clips reach it, "high" so that
# >= 95% of its alerts are real (both from out-of-fold CV, m3/improve_audio_model.py) = 3, like a high audio event.
POINTS = {"none": 0, "check": 1, "high": 3}

_STATE = {"loaded": False, "model": None, "info": None, "error": None}


# ------------------------------------------------------------------ area -> sensitivity
def _logit(p):
    p = min(max(float(p), 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _sigmoid(z):
    return 1.0 / (1.0 + math.exp(-z)) if z >= 0 else math.exp(z) / (1.0 + math.exp(z))


def area_tier(ratio):
    if ratio is None or not math.isfinite(float(ratio)):
        return "unknown"
    for lim, name in TIER_LIMITS:
        if ratio >= lim:
            return name
    return "normal"


def area_shift(ratio):
    """How much the decision logit moves down in this area (0 for unknown / at or below the city median)."""
    if ratio is None:
        return 0.0
    r = float(ratio)
    if not math.isfinite(r):                    # NaN / inf from bad data = unknown, never "detection off"
        return 0.0
    return math.log(min(max(r, 1.0), RATIO_CAP))


def threshold(base, ratio):
    """The probability threshold for this area (lower = more sensitive). See the module docstring."""
    return _sigmoid(_logit(base) - area_shift(ratio))


# ------------------------------------------------------------------ features (identical to m3/audio_extract.py)
def clip_features(emb, x16=None):
    """mean + max of the YAMNet frame embeddings (2 x 1024). x16 is unused (kept for the call signature)."""
    e = np.asarray(emb, np.float32)
    return np.concatenate([e.mean(axis=0), e.max(axis=0)]).astype(np.float32)


# ------------------------------------------------------------------ CLAP front end + encoder
def _hz2mel(f):
    f = np.asarray(f, float)
    return np.where(f >= 1000.0, 15.0 + np.log(np.maximum(f, 1e-10) / 1000.0) / (np.log(6.4) / 27.0), 3.0 * f / 200.0)


def _mel2hz(m):
    m = np.asarray(m, float)
    return np.where(m >= 15.0, 1000.0 * np.exp(np.log(6.4) / 27.0 * (m - 15.0)), 200.0 * m / 3.0)


def _mel_fb():
    fft_f = np.linspace(0, SR48 / 2, NFFT // 2 + 1)
    fpts = _mel2hz(np.linspace(_hz2mel(FMIN), _hz2mel(FMAX), NMEL + 2))
    fd = np.diff(fpts)
    sl = fpts[None, :] - fft_f[:, None]
    fb = np.maximum(0, np.minimum(-sl[:, :-2] / fd[:-1], sl[:, 2:] / fd[1:]))
    return fb * (2.0 / (fpts[2:NMEL + 2] - fpts[:NMEL]))[None, :]


_FB = {}


def clap_features(w16):
    """one 16 kHz window -> CLAP log-mel input (1, 1, 1001, 64): 16 -> 48 kHz, repeat-pad to 10 s, power mel in dB."""
    from scipy.signal import resample_poly
    if "fb" not in _FB:
        _FB["fb"] = _mel_fb()
        _FB["hann"] = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(NFFT) / NFFT)
    x = resample_poly(np.asarray(w16, np.float32), 3, 1).astype(np.float64)
    if len(x) < MAXS:
        x = np.tile(x, int(MAXS / len(x)))
        x = np.pad(x, (0, MAXS - len(x)))
    else:
        x = x[:MAXS]
    xp = np.pad(x, (NFFT // 2, NFFT // 2), mode="reflect")
    nfr = 1 + (len(xp) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(nfr)[:, None]
    spec = np.abs(np.fft.rfft(xp[idx] * _FB["hann"], axis=1)) ** 2
    return (10.0 * np.log10(np.maximum(spec @ _FB["fb"], 1e-10))).astype(np.float32)[None, None]


def windows(x16):
    """hazard_monitor's windowing: 1.5 s pieces, a last piece shorter than 0.75 s dropped unless it is the only one."""
    wins = [x16[i:i + WIN] for i in range(0, len(x16), WIN)]
    if len(wins) > 1 and len(wins[-1]) < WIN // 2:
        wins.pop()
    return [w for w in wins if len(w) > 0]


def window_details(x16):
    """Per 1.5 s window: (SVM decision values, fingerprints). A fingerprint is the window's point in the SVM's own
    input space (signed sqrt, standardised), scaled to length 1: what the false-alarm memory compares. It is 768
    numbers from the encoder, not audio, and the sound cannot be played back from it. (None, None) for empty audio."""
    m = _STATE["model"]
    x16 = np.asarray(x16, np.float32).reshape(-1)
    ws = windows(x16)
    if not ws:
        return None, None
    A = np.vstack([m["session"].run(None, {"features": clap_features(w)})[0] for w in ws]).astype(np.float64)
    x = (np.sign(A) * np.sqrt(np.abs(A)) - m["mu"]) / m["sd"]
    d2 = m["sv2"][None] - 2 * x @ m["sv"].T + (x ** 2).sum(1)[:, None]
    scores = np.exp(-m["gamma"] * d2) @ m["dual"] + m["b"]
    return scores, x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def clap_score(x16):
    """The event score: the strongest 1.5 s window's SVM decision value (None for empty audio)."""
    scores, _ = window_details(x16)
    return None if scores is None else float(scores.max())


def window_probability(score):
    """A window's SVM score -> the same calibrated probability assess() reports (CLAP model only)."""
    a, b = _STATE["model"]["platt"]
    return _sigmoid(a * float(score) + b)


def _load_clap():
    if not (os.path.exists(CLAP_HEAD_PATH) and os.path.exists(CLAP_ONNX_PATH)):
        raise FileNotFoundError("CLAP model files are not in models/")
    import onnxruntime as ort                    # optional dependency: without it the YAMNet model is used
    d = np.load(CLAP_HEAD_PATH, allow_pickle=False)
    info = json.loads(str(d["info"][0]))
    if info.get("kind") != "clap_svm":
        raise ValueError(f"unexpected model kind {info.get('kind')}")
    so = ort.SessionOptions()
    so.intra_op_num_threads = 1                  # ~0.2 s per 1.5 s window on one core; leaves the rest of the app alone
    so.inter_op_num_threads = 1
    sess = ort.InferenceSession(CLAP_ONNX_PATH, so, providers=["CPUExecutionProvider"])
    sv = d["sv"].astype(np.float64)
    model = {"session": sess, "sv": sv, "sv2": (sv ** 2).sum(1), "dual": d["dual"].astype(np.float64),
             "b": float(d["b"]), "gamma": float(d["gamma"]), "mu": d["mu"].astype(np.float64),
             "sd": d["sd"].astype(np.float64), "platt": tuple(float(v) for v in info["platt"])}
    return model, info


# ------------------------------------------------------------------ model
@locked
def load(path=None):
    """The CLAP model if it can run here, else the YAMNet model. An explicit path loads that YAMNet-feature model."""
    if _STATE["loaded"]:
        return _STATE["model"] is not None
    _STATE["loaded"] = True
    if path is None:
        try:
            model, info = _load_clap()
            _STATE.update(model=model, info=info)
            return True
        except Exception as exc:  # noqa: BLE001 - no onnxruntime / files: fall back to the YAMNet model below
            _STATE["clap_error"] = str(exc)
    try:
        d = np.load(path or MODEL_PATH, allow_pickle=False)
        info = json.loads(str(d["info"][0]))
        if int(info.get("n_features", N_FEATURES)) != N_FEATURES:     # a model built for other features: refuse
            raise ValueError(f"model expects {info.get('n_features')} features, this code builds {N_FEATURES}")
        if info["kind"] == "logreg":
            model = {"mean": d["mean"], "scale": d["scale"], "coef": d["coef"], "intercept": float(d["intercept"][0])}
        elif info["kind"] == "multiclass":
            # average of softmax heads over the 10 sound types; P(danger) = sum of the danger types' probabilities
            heads = [(d[f"W{i}"].astype(np.float64), d[f"b{i}"].astype(np.float64), float(d["power"][i]))
                     for i in range(int(info["n_heads"]))]
            model = {"heads": heads, "danger": np.asarray(d["danger_idx"], int)}
        elif info["kind"] == "forest":
            model = {k: d[k] for k in ("feature", "threshold", "left", "right", "value", "roots")}
        else:
            raise ValueError(f"unknown model kind {info['kind']}")
        _STATE.update(model=model, info=info)
        return True
    except Exception as exc:  # noqa: BLE001 - optional: no model -> None, the rest of the app is unchanged
        _STATE["error"] = str(exc)
        return False


def probability(feat):
    """P(danger sound) for one clip feature vector."""
    m, kind = _STATE["model"], _STATE["info"]["kind"]
    f = np.asarray(feat, np.float64)
    if kind == "logreg":
        return _sigmoid(float(((f - m["mean"]) / m["scale"]) @ m["coef"] + m["intercept"]))
    if kind == "multiclass":
        ps = []
        for W, b, power in m["heads"]:
            x = np.sign(f) * np.abs(f) ** power if power != 1.0 else f
            z = x @ W + b
            e = np.exp(z - z.max())
            ps.append(float(e[m["danger"]].sum() / e.sum()))
        return float(np.mean(ps))
    ps = []
    for root in m["roots"]:                     # forest: average of the trees' leaf probabilities
        n = int(root)
        while m["left"][n] >= 0:
            n = int(m["left"][n] if f[m["feature"][n]] <= m["threshold"][n] else m["right"][n])
        ps.append(float(m["value"][n]))
    return float(np.mean(ps))


def assess(emb, x16, area_ratio=None):
    """
    -> dict | None. None when the model is not available (never invents a detection).
       probability, threshold (this area), area_ratio, area_tier, detected, level (none/check/high), points, reasons
    """
    if not load():
        return None
    info = _STATE["info"]
    clap_extra = {}
    if info["kind"] == "clap_svm":
        if x16 is None or len(x16) == 0:
            return None
        scores, fps = window_details(x16)
        if scores is None:
            return None
        i = int(np.argmax(scores))
        s = float(scores[i])
        a, b = _STATE["model"]["platt"]
        p = _sigmoid(a * s + b)
        # for the false-alarm memory (false_alarm_memory.py): the strongest window's raw score and fingerprint.
        # audio_intel's stored summary keeps neither (it whitelists keys), so they live only in memory here.
        clap_extra = {"score": round(s, 4), "fingerprint": fps[i].astype(np.float32)}
    else:
        if emb is None or len(emb) == 0:
            return None
        p = probability(clip_features(emb, x16))
    t = threshold(info["base_threshold"], area_ratio)
    t_high = threshold(info["high_threshold"], area_ratio)
    level = "high" if p >= t_high else ("check" if p >= t else "none")
    tier = area_tier(area_ratio)
    reasons = []
    if level != "none":
        reasons.append(f"המודל הקולי זיהה צליל שדומה לצרחה או למכה (ציון {p:.0%}, סף באזור הזה {t:.0%}). "
                       "צחוק, קהל וספורט נשמעים לפעמים דומה - זה לא אישור לסכנה")
    area_ratio = area_ratio if tier != "unknown" else None
    if tier in ("elevated", "high"):
        reasons.append(f"{TIER_HE[tier]} (פי {area_ratio:.1f} מהחציון): הרגישות לזיהוי קולי הוגברה")
    return {"model": info.get("version"), "probability": round(p, 4), "threshold": round(t, 4),
            "base_threshold": info["base_threshold"], "high_threshold": round(t_high, 4),
            "area_ratio": None if area_ratio is None else round(float(area_ratio), 3), "area_tier": tier,
            "detected": level != "none", "level": level, "points": POINTS[level], "reasons": reasons, **clap_extra}


def status():
    load()
    if _STATE["model"] is None:
        return {"available": False, "reason": _STATE["error"], "clap": _STATE.get("clap_error")}
    i = _STATE["info"]
    return {"available": True, "version": i.get("version"), "kind": i.get("kind"),
            "base_threshold": i.get("base_threshold"), "high_threshold": i.get("high_threshold"),
            "clap_unavailable_reason": _STATE.get("clap_error")}


def _reset_for_tests():
    _STATE.update(loaded=False, model=None, info=None, error=None, clap_error=None)
