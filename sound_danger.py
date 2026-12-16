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

What it never does: start SOS on its own. A detection is one piece of acoustic evidence (the same microphone as the
other audio detectors), which opens the "are you OK?" check / a hazard popup; risk_module still needs an independent
source (keywords, motion, wearable, retrigger) for anything automatic.
"""
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "models", "sound_danger.npz")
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


# ------------------------------------------------------------------ model
def load(path=None):
    if _STATE["loaded"]:
        return _STATE["model"] is not None
    _STATE["loaded"] = True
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
    if not load() or emb is None or len(emb) == 0:
        return None
    info = _STATE["info"]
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
            "detected": level != "none", "level": level, "points": POINTS[level], "reasons": reasons}


def status():
    load()
    if _STATE["model"] is None:
        return {"available": False, "reason": _STATE["error"]}
    i = _STATE["info"]
    return {"available": True, "version": i.get("version"), "kind": i.get("kind"),
            "base_threshold": i.get("base_threshold"), "high_threshold": i.get("high_threshold")}


def _reset_for_tests():
    _STATE.update(loaded=False, model=None, info=None, error=None)
