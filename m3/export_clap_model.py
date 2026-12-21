# -*- coding: utf-8 -*-
"""Export the CLAP sound-danger model for the desktop app (sound_danger.py, kind "clap_svm").

Input (research_data/, not in git): the head that passed the preregistered test of 21.12.2026
(exp_r95/robust/final/final_base.npz, sha256 in m3/clap_final/PREREG.json) and its out-of-fold scores
(exp_r95/robust/oof/base_main.pkl: every train+val clip scored by a model that did not train on it, 1.5 s windows).

Nothing is refitted on test data. From the OOF scores only:
  check = the preregistered threshold (pooled OOF recall 95%), the one the one-shot test judged;
  high  = the lowest threshold whose false windows per hour on normal sounds are no more than the M3 LR's "high"
          (m3/audio_improve.json): the continuous listener keeps the same false-alarm budget it has today.
          (A ">= 95% of alerts real" rule at this data's 15% danger share would leave 4% recall, so it is reported,
          not used; the shipped model does not reach it on these verified labels either.)
  Platt = P(danger) = sigmoid(a * score + b), fitted on the OOF clip scores, so the area rule
          logit(t) = logit(t0) - log(ratio) works exactly as for the YAMNet model.
Writes models/sound_danger_clap.npz and m3/clap_export.json.
Run with the research python (needs sklearn + the exp_r95 helpers):  python m3/export_clap_model.py
The encoder itself: m3/clap_onnx_fp16.py -> models/clap_audio.onnx."""
import hashlib
import json
import os
import pickle
import sys

import numpy as np

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = os.environ.get("LG_EXP_R95", "C:/Users/admin/Downloads/LifeGuard_Windows_Refresh/lifeguard/research_data/exp_r95")
sys.argv = sys.argv[:1]
sys.path.insert(0, E + "/robust")
import robeval as R  # noqa: E402

HEAD = E + "/robust/final/final_base.npz"
HEAD_SHA = "3eff0ee4657ea90675cd29c1bdb3e73a3b21b4ca23597b4570f0a8d8197e92e5"
WIN_S = 1.5


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def platt(s, y, iters=50):
    """Newton logistic fit of y on one score (no regularisation; monotone, so it never changes a decision)."""
    a, b = 1.0, 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(a * s + b)))
        g = np.array([((p - y) * s).sum(), (p - y).sum()])
        w = p * (1 - p)
        H = np.array([[(w * s * s).sum(), (w * s).sum()], [(w * s).sum(), w.sum()]])
        step = np.linalg.solve(H, g)
        a, b = a - step[0], b - step[1]
        if np.abs(step).max() < 1e-10:
            break
    return float(a), float(b)


def main():
    assert sha(HEAD) == HEAD_SHA, "final_base.npz is not the head the preregistered test used"
    H = np.load(HEAD)
    T = float(H["threshold"])
    o = pickle.load(open(E + "/robust/oof/base_main.pkl", "rb"))
    wins = o["wins"]
    ev = np.array([w.max() for w in wins])
    P, N = R.POS, R.NEG
    assert abs(R.thr(ev[P], 0.95) - T) < 1e-12, "OOF scores do not reproduce the preregistered threshold"
    neg_w = np.concatenate([wins[i] for i in np.where(N)[0]])
    neg_hours = len(neg_w) * WIN_S / 3600
    fa_cap = json.load(open(os.path.join(REPO, "m3", "audio_improve.json"), encoding="utf-8"))["cv"]["high_rule"]["fa_cap_per_hour"]

    def at(t):
        tp, fp = int((ev[P] >= t).sum()), int((ev[N] >= t).sum())
        return {"threshold": float(t), "recall": tp / P.sum(), "precision": tp / max(1, tp + fp),
                "false_flag_rate": fp / N.sum(), "fa_per_hour": float((neg_w >= t).sum() / neg_hours)}

    cand = np.unique(ev[P | N])
    ok = [t for t in cand if t >= T and at(t)["fa_per_hour"] <= fa_cap]
    t_high = float(min(ok))
    y = np.r_[np.ones(P.sum()), np.zeros(N.sum())]
    a, b = platt(np.r_[ev[P], ev[N]], y)
    sig = lambda s: 1 / (1 + np.exp(-(a * s + b)))  # noqa: E731
    info = {"version": "clap_svm_2026-12-21", "kind": "clap_svm", "encoder": "laion/clap-htsat-unfused audio encoder "
            "(pooled 768-d), models/clap_audio.onnx", "window_s": WIN_S, "repeat_pad_s": 10.0,
            "score_check": T, "score_high": t_high, "platt": [a, b],
            "base_threshold": float(sig(T)), "high_threshold": float(sig(t_high)),
            "head_sha256": HEAD_SHA, "preregistered": "m3/clap_final/PREREG.json"}
    out = os.path.join(REPO, "models", "sound_danger_clap.npz")
    np.savez_compressed(out, sv=H["sv"].astype(np.float32), dual=H["dual"].astype(np.float32),
                        b=np.float32(H["b"]), gamma=np.float64(H["gamma"]), mu=H["mu"].astype(np.float32),
                        sd=H["sd"].astype(np.float32), info=np.array([json.dumps(info)]))
    sh = np.asarray(R.M.shipped, float)          # OOF scores of the shipped 10-type recipe, same clips and labels
    t_sh = 0.6808474619092217                    # its "high" (models/sound_danger.npz)
    shipped = {"threshold": t_sh, "recall": float((sh[P] >= t_sh).mean()), "false_flag_rate": float((sh[N] >= t_sh).mean())}
    for k, t in (("check", T), ("high", t_high)):
        r, f = at(t)["recall"], at(t)["false_flag_rate"]
        info[f"p37_{k}"] = 0.37 * r / (0.37 * r + 0.63 * f)
    rep = {"info": info, "shipped_high_same_oof": shipped, "oof_clips": {"danger": int(P.sum()), "normal": int(N.sum())},
           "neg_hours": neg_hours, "fa_cap_per_hour_from_m3_lr": fa_cap,
           "check": at(T), "high": at(t_high), "file_sha256": sha(out)}
    json.dump(rep, open(os.path.join(REPO, "m3", "clap_export.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps(rep, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
