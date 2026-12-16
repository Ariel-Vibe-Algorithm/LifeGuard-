# -*- coding: utf-8 -*-
"""
improve_audio_model.py - improvement round after M3 (16.12): reach >= 85% detection of danger sounds.

What the experiments showed (5-fold uploader-grouped CV on train+val, never the spent test split):
- Every classifier on the YAMNet features ends near the same curve; what limits precision is "blow" (a punch sounds
  like a clap, a kitchen thud or a sports hit) and noisy labels (m3/label_rules.py).
- What helped: teaching the model the 10 sound types instead of "danger / not danger" (softmax over the types,
  P(danger) = P(scream) + P(blow)), and averaging two such heads. PANNs MobileNetV2 helped about the same but needs a
  second network at runtime, so it is not used.

This script:
1. Out-of-fold (OOF) scores on train+val for the shipped binary LR and the new 10-type model, on 1.5 s windows too.
2. Thresholds from the OOF scores only: "check" = recall 85%, "high" = precision >= 95%.
3. Exports the new model (numpy-only) to models/sound_danger.npz.
4. ONE check on the fresh, never-seen test set (uploaders absent from the whole collection), with the success
   criteria fixed in PREREGISTERED below before that set was scored.
Writes m3/audio_improve.json and re-renders docs/index.html (with m3/audio_results.json from compare_audio_models).

Usage (after compare_audio_models.py, which it supersedes for the exported model):
  python m3/improve_audio_model.py --features features.npz --windows windows.npz \
      --fresh-features features_fresh.npz --fresh-windows windows_fresh.npz
"""
import argparse
import collections
import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "m3"))
import label_rules  # noqa: E402

OUT_JSON = ROOT / "m3" / "audio_improve.json"
OUT_MODEL = ROOT / "models" / "sound_danger.npz"
TARGET_RECALL = 0.85
HIGH_PRECISION = 0.95
WIN_S = 1.5
SEED = 42
DANGER = ("scream", "blow")
PREREGISTERED = [        # fixed (and committed) before the fresh set was scored; the run reports exactly these
    "Primary: on the fresh set, recall of the new model at its 'check' threshold (fixed from OOF, recall 85%) is "
    ">= 85% of danger clips, with the title-cleaned labels; also reported with the original labels.",
    "Secondary: at equal recall (85%) the new model has higher precision than the shipped LR on the fresh set, "
    "and a higher ROC-AUC (both label sets, same clips, same run).",
    "Secondary: precision at the 'high' threshold on the fresh set is >= 90%.",
    "Decision rule (manager, fixed before the run): all pass -> ship. Primary passes, a secondary fails -> ship and "
    "say which failed. Primary fails -> thresholds stay (no tuning on fresh data); ship only if the new model still "
    "beats the M3 LR on fresh P@R85 and AUC (original labels), with the honest recall and no '>85%' claim; otherwise "
    "restore the M3 LR. The fresh set is spent after this run.",
    "Reported, not judged: per-group flag rates; precision reweighted to the train+val sound-type mix (the fresh set "
    "has 25% danger and 40% drums vs 37% / 14% in train+val, so its raw precision is expected near 0.47 even with "
    "no degradation); window false alarms per hour; the app engine before M3 on the same clips.",
]


# ------------------------------------------------------------------ models (numpy inference identical to sound_danger)
def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def fit_head_a(X, lab):
    """signed sqrt -> standardise -> 10-type LR (C=0.001, balanced). Returns weights on the sqrt features."""
    xs = np.sign(X) * np.sqrt(np.abs(X))
    mu, sd = xs.mean(0), xs.std(0) + 1e-8
    e = LogisticRegression(C=0.001, class_weight="balanced", max_iter=1000, tol=1e-3).fit((xs - mu) / sd, lab)
    W = (e.coef_ / sd).T
    return W, e.intercept_ - (mu / sd) @ e.coef_.T, 0.5


def fit_head_b(X, lab, uploader):
    """standardise -> PCA-whiten 128 -> 10-type LR (C=0.01), weights uploader_count^-0.5, class-balanced."""
    mu, sd = X.mean(0), X.std(0) + 1e-8
    Z = (X - mu) / sd
    val, vec = np.linalg.eigh(np.cov(Z, rowvar=False))
    V = vec[:, ::-1][:, :128]; sc = np.sqrt(np.maximum(val[::-1][:128], 1e-12))
    cnt = collections.Counter(uploader)
    w = np.array([cnt[u] for u in uploader], float) ** -0.5
    for c in np.unique(lab):
        w[lab == c] *= len(lab) / len(np.unique(lab)) / w[lab == c].sum()
    e = LogisticRegression(C=0.01, max_iter=1000, tol=1e-3).fit(Z @ V / sc, lab, sample_weight=w)
    P = (V / sc) @ e.coef_.T
    return P / sd[:, None], e.intercept_ - (mu / sd) @ P, 1.0


def mc_score(X, heads, danger):
    ps = []
    for W, b, power in heads:
        x = np.sign(X) * np.abs(X) ** power if power != 1.0 else X
        ps.append(softmax(x @ W + b)[:, danger].sum(1))
    return np.mean(ps, axis=0)


def fit_mc(X, lab, uploader):
    return [fit_head_a(X, lab), fit_head_b(X, lab, uploader)]


def fit_lr(X, y):
    """The shipped model's recipe (m3/compare_audio_models.py): standardise -> binary LR C=0.001, balanced."""
    mu, sd = X.mean(0), X.std(0) + 1e-8
    e = LogisticRegression(C=0.001, class_weight="balanced", max_iter=3000).fit((X - mu) / sd, y)
    return mu, sd, e.coef_[0], e.intercept_[0]


def lr_score(X, m):
    mu, sd, w, b = m
    return 1 / (1 + np.exp(-(((X - mu) / sd) @ w + b)))


# ------------------------------------------------------------------ metrics
def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def at(y, p, t):
    f = p >= t
    tp = int((f & (y == 1)).sum()); fn = int((~f & (y == 1)).sum()); fp = int((f & (y == 0)).sum())
    tn = int((~f & (y == 0)).sum())
    lo, hi = wilson(tp, tp + fn)
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "recall": tp / max(tp + fn, 1),
            "precision": tp / (tp + fp) if tp + fp else None, "recall_ci": [lo, hi], "threshold": float(t)}


def curve(y, p):
    o = np.argsort(-p, kind="stable"); tp = np.cumsum(y[o]); rec = tp / y.sum(); prec = tp / np.arange(1, len(y) + 1)
    i85 = int(np.argmax(rec >= TARGET_RECALL))
    return {"auc": float(roc_auc_score(y, p)), "ap": float(average_precision_score(y, p)),
            "p_at_r85": float(prec[i85]), "t_r85": float(p[o][i85]),
            "t_high": float(p[o][np.where(prec >= HIGH_PRECISION)[0].max()]) if (prec >= HIGH_PRECISION).any() else None}


def windows_eval(y, wscores, t):
    neg = np.concatenate([w for w, yy in zip(wscores, y) if yy == 0])
    hours = len(neg) * WIN_S / 3600
    return {"event_recall": float(np.mean([w.max() >= t for w, yy in zip(wscores, y) if yy == 1])),
            "fa_per_hour": float((neg >= t).sum() / hours), "neg_hours": hours}


def reweighted_precision(groups, y, p, t, ref_share):
    """Precision if the clips had the train+val mix of sound types (per-type flag rates kept, types reweighted)."""
    tp = fp = 0.0
    for g, w in ref_share.items():
        s = groups == g
        if not s.any():
            continue
        rate = float(np.mean(p[s] >= t))
        if y[s].mean() >= 0.5:
            tp += w * rate
        else:
            fp += w * rate
    return tp / (tp + fp) if tp + fp else None


def per_group(groups, p, t):
    return {g: float(np.mean(p[groups == g] >= t)) for g in sorted(set(groups))}


def split_windows(win, nw):
    off = np.concatenate([[0], np.cumsum(nw)])
    return [win[off[i]:off[i + 1]].astype(np.float32) for i in range(len(nw))]


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True); ap.add_argument("--windows", required=True)
    ap.add_argument("--fresh-features"); ap.add_argument("--fresh-windows")
    a = ap.parse_args()

    d = np.load(a.features, allow_pickle=True); W = np.load(a.windows, allow_pickle=True)
    assert (d["id"] == W["id"]).all()
    m = d["split"] != "test"                                          # the test split is spent: never used here
    X = d["feat"][m].astype(np.float64); y = d["y"][m].astype(int); upl = d["uploader"][m]; grp = d["group"][m]
    wins = [w for w, k in zip(split_windows(W["win"], W["n_windows"]), m) if k]
    clean = [label_rules.clean(g, n) for g, n in zip(grp, d["name"][m])]
    yc = np.array([c[0] for c in clean]); keep = np.array([c[3] for c in clean])
    GROUPS = sorted(set(grp)); gi = np.array([GROUPS.index(g) for g in grp]); DIDX = [GROUPS.index(g) for g in DANGER]
    print(f"train+val {len(y)} clips, {y.sum()} danger; cleaned labels: {yc[keep].sum()} danger of {keep.sum()} kept",
          flush=True)

    folds = list(StratifiedGroupKFold(5, shuffle=True, random_state=0).split(X, y, upl))
    oof = {"lr": np.zeros(len(y)), "mc": np.zeros(len(y))}; oofw = {"lr": [None] * len(y), "mc": [None] * len(y)}
    for k, (tr, te) in enumerate(folds, 1):
        mlr = fit_lr(X[tr], y[tr]); mmc = fit_mc(X[tr], gi[tr], upl[tr])
        oof["lr"][te] = lr_score(X[te], mlr); oof["mc"][te] = mc_score(X[te], mmc, DIDX)
        for j in te:
            oofw["lr"][j] = lr_score(wins[j], mlr); oofw["mc"][j] = mc_score(wins[j], mmc, DIDX)
        print(f"fold {k}/5", flush=True)

    A = json.loads((ROOT / "m3" / "audio_results.json").read_text(encoding="utf-8"))["area"]
    shipped = {"check": A["base_threshold"], "high": A["high_threshold"]}   # the M3 model's own thresholds

    # "high" for the new model (manager, before the fresh run): the lowest OOF threshold with precision >= 95% AND
    # no more window false alarms per hour than the M3 model at its own "high" -> the opt-in popup never gets noisier.
    fa_cap = windows_eval(y, oofw["lr"], shipped["high"])["fa_per_hour"]
    cand = np.unique(oof["mc"][oof["mc"] >= curve(y, oof["mc"])["t_high"]])
    t_high_mc = next(float(t) for t in cand if windows_eval(y, oofw["mc"], t)["fa_per_hour"] <= fa_cap)
    cv = {"high_rule": {"fa_cap_per_hour": fa_cap, "t_high_precision_only": curve(y, oof["mc"])["t_high"]}}
    for name in ("lr", "mc"):
        c = curve(y, oof[name]); cc = curve(yc[keep], oof[name][keep])
        th = {"check": c["t_r85"], "high": t_high_mc} if name == "mc" else shipped
        cv[name] = {"orig": c, "clean": cc, "thresholds": th, "levels": {}}
        for lvl, t in th.items():
            cv[name]["levels"][lvl] = {"orig": at(y, oof[name], t), "clean": at(yc[keep], oof[name][keep], t),
                                       "windows": windows_eval(y, oofw[name], t),
                                       "per_group": per_group(grp, oof[name], t)}
    T = cv["mc"]["thresholds"]
    p85 = lambda yy, pp: curve(yy, pp)["p_at_r85"]  # noqa: E731
    for name in ("lr", "mc"):                       # spread between folds (each fold = different uploaders)
        cv[name]["per_fold"] = [{"p_at_r85": p85(y[te], oof[name][te]),
                                 "recall_at_check": float(np.mean(oof[name][te][y[te] == 1] >= cv[name]["thresholds"]["check"]))}
                                for _, te in folds]
    rng = np.random.default_rng(SEED)                # paired uploader bootstrap of the P@R85 gain
    ups = np.unique(upl); rows = {u: np.where(upl == u)[0] for u in ups}; gains = []
    for _ in range(500):
        ix = np.concatenate([rows[u] for u in rng.choice(ups, len(ups))])
        gains.append(p85(y[ix], oof["mc"][ix]) - p85(y[ix], oof["lr"][ix]))
    cv["gain_p_at_r85"] = {"point": cv["mc"]["orig"]["p_at_r85"] - cv["lr"]["orig"]["p_at_r85"],
                           "ci95": [float(np.percentile(gains, 2.5)), float(np.percentile(gains, 97.5))]}
    print(json.dumps({k: {"auc": v["orig"]["auc"], "p_at_r85": v["orig"]["p_at_r85"]} for k, v in cv.items() if k in ("lr", "mc")}), flush=True)

    # export: both heads refit on all train+val; thresholds from OOF (above)
    heads = fit_mc(X, gi, upl)
    full = mc_score(X, heads, DIDX)
    meta = {"kind": "multiclass", "version": "sound_danger_multiclass_v2", "n_features": int(X.shape[1]), "n_heads": 2,
            "groups": GROUPS, "danger_groups": list(DANGER),
            "features": "YAMNet embeddings mean(1024) + max(1024) over the clip / 1.5 s window",
            "heads": ["signed-sqrt, standardise, LR 10 types C=0.001 balanced",
                      "standardise, PCA-whiten 128, LR 10 types C=0.01, uploader^-0.5 weights"],
            "base_threshold": T["check"], "high_threshold": T["high"],
            "thresholds_from": "out-of-fold CV on train+val: check = recall 85%, high = precision >= 95%",
            "trained_on": "Freesound API collection, train+val (6,264 clips), uploader-grouped",
            "evaluated_on": "docs/index.html section 0 (fresh uploader-disjoint set, one run)"}
    arrays = {"info": np.array([json.dumps(meta)]), "danger_idx": np.array(DIDX, np.int32),
              "power": np.array([h[2] for h in heads], np.float64)}
    for i, (Wh, bh, _) in enumerate(heads):
        arrays[f"W{i}"] = Wh.astype(np.float32); arrays[f"b{i}"] = bh.astype(np.float32)
    final_lr = fit_lr(X, y)                                         # = the shipped recipe, for the fresh comparison
    OUT_MODEL.parent.mkdir(exist_ok=True)
    np.savez_compressed(OUT_MODEL, **arrays)

    out = {"preregistered": PREREGISTERED, "target_recall": TARGET_RECALL, "high_precision": HIGH_PRECISION,
           "groups": GROUPS, "cv": cv, "n_trainval": int(len(y)), "n_danger": int(y.sum()),
           "n_clean_kept": int(keep.sum()), "n_clean_danger": int(yc[keep].sum()),
           "relabel_counts": dict(collections.Counter(c[2] for c in clean if c[2])),
           "export_in_sample_recall_at_check": float(np.mean(full[y == 1] >= T["check"]))}

    if a.fresh_features:
        f = np.load(a.fresh_features, allow_pickle=True); fw = np.load(a.fresh_windows, allow_pickle=True)
        assert (f["id"] == fw["id"]).all()
        assert not set(f["uploader"]) & set(d["uploader"]), "fresh uploaders must be unseen"
        assert not set(f["id"]) & set(d["id"]), "fresh clips must be new"
        Xf = f["feat"].astype(np.float64); yf = f["y"].astype(int); gf = f["group"]
        cf = [label_rules.clean(g, n) for g, n in zip(gf, f["name"])]
        yfc = np.array([c[0] for c in cf]); kf = np.array([c[3] for c in cf])
        winf = split_windows(fw["win"], fw["n_windows"])
        sc = {"mc": mc_score(Xf, heads, DIDX), "lr": lr_score(Xf, final_lr)}
        wsc = {"mc": [mc_score(w, heads, DIDX) for w in winf], "lr": [lr_score(w, final_lr) for w in winf]}
        share = {g: float(np.mean(grp == g)) for g in GROUPS}       # train+val mix of the 10 sound types
        fr = {"n": int(len(yf)), "n_danger": int(yf.sum()), "n_uploaders": int(len(set(f["uploader"]))),
              "n_clean_kept": int(kf.sum()), "n_clean_danger": int(yfc[kf].sum()),
              "group_counts": dict(collections.Counter(gf.tolist())), "models": {}}
        for name in ("lr", "mc"):
            th = cv[name]["thresholds"]
            r = {"orig": curve(yf, sc[name]), "clean": curve(yfc[kf], sc[name][kf]), "levels": {}}
            for lvl, t in th.items():
                r["levels"][lvl] = {"orig": at(yf, sc[name], t), "clean": at(yfc[kf], sc[name][kf], t),
                                    "windows": windows_eval(yf, wsc[name], t), "per_group": per_group(gf, sc[name], t),
                                    "precision_trainval_mix": reweighted_precision(gf, yf, sc[name], t, share)}
            fr["models"][name] = r
        app_any = f["app_any"].astype(bool)                          # the app's engine before this work
        fr["models"]["app"] = {"levels": {"check": {"orig": at(yf, app_any.astype(float), 0.5),
                                                    "clean": at(yfc[kf], app_any[kf].astype(float), 0.5),
                                                    "per_group": per_group(gf, app_any.astype(float), 0.5)}}}
        mc = fr["models"]["mc"]; lr = fr["models"]["lr"]
        fr["verdict"] = {
            "primary_clean": mc["levels"]["check"]["clean"]["recall"] >= TARGET_RECALL,
            "primary_orig": mc["levels"]["check"]["orig"]["recall"] >= TARGET_RECALL,
            "secondary_precision_vs_lr_orig": mc["orig"]["p_at_r85"] > lr["orig"]["p_at_r85"],
            "secondary_precision_vs_lr_clean": mc["clean"]["p_at_r85"] > lr["clean"]["p_at_r85"],
            "secondary_auc_vs_lr_orig": mc["orig"]["auc"] > lr["orig"]["auc"],
            "secondary_auc_vs_lr_clean": mc["clean"]["auc"] > lr["clean"]["auc"],
            "secondary_high_precision": (mc["levels"]["high"]["orig"]["precision"] or 0) >= 0.90}
        rng = np.random.default_rng(SEED)
        pick = np.sort(rng.choice(len(yf), 30, replace=False))
        fr["sample"] = [{"id": str(f["id"][i]), "name": str(f["name"][i]), "group": str(gf[i]), "y": int(yf[i]),
                         "y_clean": int(yfc[i]), "kept": bool(kf[i]), "reason": cf[i][2],
                         "p": round(float(sc["mc"][i]), 4),
                         "level": "high" if sc["mc"][i] >= T["high"] else ("check" if sc["mc"][i] >= T["check"] else "none"),
                         "p_lr": round(float(sc["lr"][i]), 4), "app": bool(app_any[i])} for i in pick]
        out["fresh"] = fr
        print(json.dumps(fr["verdict"]), flush=True)

    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        import compare_audio_models as C                              # re-render the page with the new section
        C.write_page(improve=out)
    except AttributeError:
        print("page not re-rendered: run compare_audio_models.py once to refresh docs/index.html")
    print("wrote", OUT_JSON, OUT_MODEL)


if __name__ == "__main__":
    main()
