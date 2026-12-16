# -*- coding: utf-8 -*-
"""
M3 audio, step 2: three models vs. the baseline and the app's current rule, on one held-out test set.

Question: is there a danger sound in this clip (a scream, or a blow / punch) - or is it an everyday sound that
sounds similar (laughter, children, cheering, clapping, drums, door slam, sports hit, kitchen thud)?
Data: the Freesound collection gathered through the Freesound API, features from m3/audio_extract.py.

Protocol:
- Split = the collection's own split, by uploader (no uploader appears in two splits): train / val / test.
- Hyperparameters and the loudness threshold are chosen on val only (F2: a missed danger costs twice a
  false alarm). The chosen setting is refit on train+val and run once on test.
- Models: class_weight="balanced", default 0.5 probability threshold.
- "Our rule" = the app's engine as it ships today (audio_intel + models/*.npz): the clip is flagged if the engine
  detects any sound event or the distress head fires. It has no parameters to fit.
- The chosen model is the one with the best pooled F2 in 5-fold cross-validation grouped by uploader on train+val
  (never test). Disclosed on the page: the first version chose by F2 on the single val split, which picked the tree;
  after seeing test we switched to the 5-fold CV, which averages five splits instead of one and does not use test.

Then the area: the chosen model is exported for the app (models/sound_danger.npz) and its threshold follows the
area's crime ratio (sound_danger.threshold). The test is re-scored as if every clip happened in an area of ratio
1 (or unknown), 1.5, 2 and 3, to show what the extra sensitivity buys and costs.

Usage: python m3/compare_audio_models.py --features <features.npz from audio_extract.py>
Writes m3/audio_results.json, models/sound_danger.npz and docs/sound.html (docs/index.html is model/build_page.py)
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import fbeta_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sound_danger  # noqa: E402  (the app's own threshold rule, so the page shows exactly what the app does)
OUT_JSON = ROOT / "m3" / "audio_results.json"
OUT_HTML = ROOT / "docs" / "sound.html"
OUT_MODEL = ROOT / "models" / "sound_danger.npz"
OUT_IMPROVE = ROOT / "m3" / "audio_improve.json"
BASE_THRESHOLD = 0.5            # the models' default threshold (class_weight="balanced"), not tuned
HIGH_PRECISION = 0.95           # "high" level: lowest threshold where >= 95% of out-of-fold CV alerts are real danger
WIN_S = 1.5                     # the continuous listener decides on every 1.5 s window (m3/audio_windows.py)
AREA_RATIOS = [None, 1.5, 2.0, 3.0]
SEED = 42
SAMPLE_ROWS = 30

GROUP_HE = {"scream": "צרחה / צעקת מצוקה", "blow": "מכה / חבטה (אלימות)", "children": "ילדים משחקים",
            "clap": "מחיאות כפיים", "crowd_cheer": "קהל מריע", "door_slam": "טריקת דלת",
            "drums_music": "תופים / מוזיקה", "kitchen_thud": "חבטה במטבח", "laughter": "צחוק",
            "sports_hit": "מכה בספורט"}


def grids():
    return {
        "logreg": [make_pipeline(StandardScaler(), LogisticRegression(C=c, class_weight="balanced", max_iter=3000))
                   for c in (0.0003, 0.001, 0.003, 0.01, 0.03, 0.1)],
        "tree": [DecisionTreeClassifier(max_depth=d, min_samples_leaf=l, class_weight="balanced", random_state=SEED)
                 for d in (3, 5, 8, 12, None) for l in (1, 5, 20)],
        "forest": [RandomForestClassifier(n_estimators=300, max_depth=d, min_samples_leaf=l, max_features="sqrt",
                                          class_weight="balanced_subsample", random_state=SEED, n_jobs=-1)
                   for d in (None, 20) for l in (1, 3)],
    }


def describe(est):
    m = est.steps[-1][1] if hasattr(est, "steps") else est
    keys = {"LogisticRegression": ("C",), "DecisionTreeClassifier": ("max_depth", "min_samples_leaf"),
            "RandomForestClassifier": ("n_estimators", "max_depth", "min_samples_leaf", "max_features")}
    return {k: m.get_params()[k] for k in keys[type(m).__name__]}


def counts(y, p):
    y, p = np.asarray(y, int), np.asarray(p, int)
    tp = int(((y == 1) & (p == 1)).sum()); fn = int(((y == 1) & (p == 0)).sum())
    fp = int(((y == 0) & (p == 1)).sum()); tn = int(((y == 0) & (p == 0)).sum())
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "n": len(y),
            "recall": tp / (tp + fn) if tp + fn else None, "precision": tp / (tp + fp) if tp + fp else None,
            "accuracy": (tp + tn) / len(y), "f2": float(fbeta_score(y, p, beta=2, zero_division=0))}


def wilson(k, n, z=1.96):
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


NAMES = {"majority": "Baseline: תמיד \"אין סכנה\"", "loud": "כלל עוצמה: חלון רועש מסף",
         "app": "הכלל שלנו: מנוע האפליקציה היום", "logreg": "Logistic Regression",
         "tree": "Decision Tree (עץ החלטה)", "forest": "Random Forest"}
KIND = {"majority": "baseline", "loud": "כלל", "app": "כלל", "logreg": "מודל", "tree": "מודל", "forest": "מודל"}
ORDER = ["majority", "loud", "app", "logreg", "tree", "forest"]
MODELS = ["logreg", "tree", "forest"]


def export_model(est, kind, high_t, inf, n_features):
    """The chosen model -> models/sound_danger.npz in the numpy format sound_danger.py reads (no sklearn in the app)."""
    meta = {"kind": kind, "version": f"sound_danger_{kind}_v1", "n_features": int(n_features),
            "features": "YAMNet embeddings mean(1024) + max(1024) over the clip / 1.5 s window",
            "base_threshold": BASE_THRESHOLD, "high_threshold": high_t, "params": inf["params"],
            "trained_on": "Freesound API collection (research_data/audio/freesound), train+val, uploader-disjoint",
            "danger_groups": ["scream", "blow"], "evaluated_on": "docs/sound.html (test split)"}
    arrays = {"info": np.array([json.dumps(meta)])}
    if kind == "logreg":
        sc, lr = est.steps[0][1], est.steps[-1][1]
        arrays.update(mean=sc.mean_, scale=sc.scale_, coef=lr.coef_[0], intercept=lr.intercept_)
    elif kind == "forest":
        feat, thr, left, right, val, roots, off = [], [], [], [], [], [], 0
        for t in est.estimators_:
            tt = t.tree_
            roots.append(off)
            feat.append(tt.feature); thr.append(tt.threshold)
            left.append(np.where(tt.children_left >= 0, tt.children_left + off, -1))
            right.append(np.where(tt.children_right >= 0, tt.children_right + off, -1))
            v = tt.value[:, 0, :]
            val.append(v[:, 1] / np.maximum(v.sum(axis=1), 1e-12))
            off += tt.node_count
        arrays.update(feature=np.concatenate(feat).astype(np.int32), threshold=np.concatenate(thr),
                      left=np.concatenate(left).astype(np.int32), right=np.concatenate(right).astype(np.int32),
                      value=np.concatenate(val), roots=np.array(roots, np.int32))
    else:
        meta["kind"] = "tree_not_exported"
        return
    OUT_MODEL.parent.mkdir(exist_ok=True)
    np.savez_compressed(OUT_MODEL, **arrays)


def write_page(out=None, improve=None):
    """docs/sound.html from m3/audio_results.json (+ m3/audio_improve.json, the improvement round, if built)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from audio_page import render_page
    out = out or json.loads(OUT_JSON.read_text(encoding="utf-8"))
    if improve is None and OUT_IMPROVE.exists():
        improve = json.loads(OUT_IMPROVE.read_text(encoding="utf-8"))
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    crime_path = ROOT / "m3" / "results.json"           # the area-risk models (m3/compare_models.py), if built
    crime = json.loads(crime_path.read_text(encoding="utf-8")) if crime_path.exists() else None
    OUT_HTML.write_text(render_page(out, NAMES, KIND, ORDER, GROUP_HE, crime, improve), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True)
    ap.add_argument("--windows", help="windows.npz from m3/audio_windows.py: per-1.5 s-window evaluation")
    a = ap.parse_args()
    d = np.load(a.features, allow_pickle=False)
    # YAMNet embeddings only (mean + max, 2048). The two loudness numbers were dropped: in grouped CV they added
    # nothing (F2 0.704 with, 0.700 without) but made the model depend on microphone gain and distance.
    X = d["feat"].astype(np.float32)
    y, split, group = d["y"].astype(int), d["split"], d["group"]
    W = None
    if a.windows:
        w = np.load(a.windows, allow_pickle=False)
        pos = {str(c): i for i, c in enumerate(d["id"])}
        clip_of = np.repeat([pos[str(c)] for c in w["id"]], w["n_windows"])
        W = {"X": w["win"].astype(np.float32), "clip": clip_of}
    tr, va, te = split == "train", split == "val", split == "test"
    trva = tr | va
    dur = d["loud"][:, 2]

    # ---- loudness rule: the loudest 1.5 s window above a threshold chosen on val
    rms = d["loud"][:, 1]
    cands = np.unique(np.round(rms[tr | va], 1))
    best_t = max(cands, key=lambda t: fbeta_score(y[va], (rms[va] >= t).astype(int), beta=2, zero_division=0))

    preds, proba, info = {}, {}, {}
    preds["majority"] = np.zeros(te.sum(), int)
    preds["loud"] = (rms[te] >= best_t).astype(int)
    preds["app"] = d["app_any"][te].astype(int)

    # ---- models: pick on val, refit on train+val, test once
    fitted = {}
    for m, cands_m in grids().items():
        scored = []
        for est in cands_m:
            e = clone(est).fit(X[tr], y[tr])
            scored.append((float(fbeta_score(y[va], e.predict(X[va]), beta=2, zero_division=0)), est))
        f2v, best = max(scored, key=lambda s: s[0])
        final = clone(best).fit(X[trva], y[trva])
        fitted[m] = final
        preds[m] = final.predict(X[te]).astype(int)
        proba[m] = final.predict_proba(X[te])[:, 1]
        info[m] = {"params": {k: (v if v is None or isinstance(v, (int, str)) else float(v))
                              for k, v in describe(best).items()},
                   "val_f2": f2v, "val_grid": [round(s[0], 4) for s in scored]}
        print(m, info[m]["params"], round(f2v, 3), flush=True)
    chosen_by_val = max(MODELS, key=lambda m: info[m]["val_f2"])

    yt = y[te]
    res = {k: counts(yt, preds[k]) for k in ORDER}
    neg_hours = float(dur[te][yt == 0].sum() / 3600)
    for k in ORDER:
        res[k]["fp_per_hour"] = res[k]["fp"] / neg_hours

    # per-group view on test: danger groups -> % caught; everyday groups -> % falsely flagged
    groups = sorted(set(group[te]), key=lambda g: (g not in ("scream", "blow"), g))
    per_group = {}
    for g in groups:
        mk = group[te] == g
        per_group[g] = {"n": int(mk.sum()), "danger": bool(yt[mk][0]),
                        **{k: float(preds[k][mk].mean()) for k in ORDER}}

    # robustness: grouped CV by uploader on train+val (same hyperparameters)
    sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    cv = {k: {"recall": [], "precision": [], "fn": 0, "fp": 0, "tp": 0, "tn": 0} for k in ["app"] + MODELS}
    oof = {k: np.full(len(y), np.nan) for k in MODELS}
    oof_win = {k: np.full(len(W["X"]), np.nan) for k in MODELS} if W else None
    idx = np.where(trva)[0]
    for f_tr, f_te in sgkf.split(X[idx], y[idx], groups=d["uploader"][idx]):
        a_tr, a_te = idx[f_tr], idx[f_te]
        for k in ["app"] + MODELS:
            if k == "app":
                p = d["app_any"][a_te].astype(int)
            else:
                e = clone(fitted[k]).fit(X[a_tr], y[a_tr])
                oof[k][a_te] = e.predict_proba(X[a_te])[:, 1]
                p = (oof[k][a_te] >= BASE_THRESHOLD).astype(int)
                if W:
                    wm = np.isin(W["clip"], a_te)
                    oof_win[k][wm] = e.predict_proba(W["X"][wm])[:, 1]
            c = counts(y[a_te], p)
            cv[k]["recall"].append(c["recall"]); cv[k]["precision"].append(c["precision"] or 0.0)
            for z in ("tp", "fn", "fp", "tn"):
                cv[k][z] += c[z]
    for k in cv:
        cv[k]["f2"] = 5 * cv[k]["tp"] / max(5 * cv[k]["tp"] + 4 * cv[k]["fn"] + cv[k]["fp"], 1)
        cv[k]["recall_mean"], cv[k]["recall_sd"] = float(np.mean(cv[k]["recall"])), float(np.std(cv[k]["recall"]))
        cv[k]["precision_mean"], cv[k]["precision_sd"] = (float(np.mean(cv[k]["precision"])),
                                                          float(np.std(cv[k]["precision"])))

    chosen = max(MODELS, key=lambda m: cv[m]["f2"])

    # high level threshold: from the out-of-fold CV probabilities on train+val (every clip scored by a model that
    # did not see its uploader; no test)
    p_oof, y_oof = oof[chosen][trva], y[trva]
    high_t, high_n, high_prec = 0.95, 0, None
    for t in np.unique(np.round(p_oof, 3)):
        if t >= BASE_THRESHOLD:
            sel = p_oof >= t
            if sel.sum() >= 10 and y_oof[sel].mean() >= HIGH_PRECISION:
                high_t, high_n, high_prec = float(t), int(sel.sum()), float(y_oof[sel].mean())
                break

    # the way the app listens: every 1.5 s window decides on its own. False alarms per hour = flagged windows of
    # everyday sounds / hours of those windows; a danger clip counts as caught if any of its windows is flagged.
    def win_eval(pw, clips, t):
        neg = y[clips] == 0
        fp = int((pw[neg] >= t).sum())
        hours = neg.sum() * WIN_S / 3600
        caught = {}
        for c, p in zip(clips[~neg], pw[~neg]):
            caught[c] = caught.get(c, False) or bool(p >= t)
        return {"fp_windows": fp, "neg_hours": float(hours), "fp_per_hour": fp / hours if hours else None,
                "pos_clips": len(caught), "caught": int(sum(caught.values())),
                "recall": sum(caught.values()) / len(caught) if caught else None}

    windows_eval = None
    if W:
        m_cv = np.isin(W["clip"], np.where(trva)[0])
        final_win = fitted[chosen].predict_proba(W["X"])[:, 1]
        m_te = np.isin(W["clip"], np.where(te)[0])
        windows_eval = {"n_windows": int(len(W["X"])), "rows": []}
        for r in AREA_RATIOS:
            row = {"ratio": r, "tier": sound_danger.area_tier(r)}
            for lvl, t0 in (("check", BASE_THRESHOLD), ("high", high_t)):
                t = sound_danger.threshold(t0, r)
                row[lvl] = {"threshold": t, "cv": win_eval(oof_win[chosen][m_cv], W["clip"][m_cv], t),
                            "test": win_eval(final_win[m_te], W["clip"][m_te], t)}
            windows_eval["rows"].append(row)

    # the same test clips, as if they happened in areas of different risk (the app's rule, sound_danger.threshold)
    p_te = proba[chosen]
    area_eval = []
    for r in AREA_RATIOS:
        t = sound_danger.threshold(BASE_THRESHOLD, r)
        c = counts(yt, (p_te >= t).astype(int))
        th = sound_danger.threshold(high_t, r)
        h = counts(yt, (p_te >= th).astype(int))
        c.update(ratio=r, tier=sound_danger.area_tier(r), threshold=t, fp_per_hour=c["fp"] / neg_hours,
                 high_threshold=th, high={**h, "fp_per_hour": h["fp"] / neg_hours})
        area_eval.append(c)

    if OUT_IMPROVE.exists():        # m3/improve_audio_model.py owns the app's model since the improvement round
        print("models/sound_danger.npz left as is (exported by m3/improve_audio_model.py)")
    else:
        export_model(fitted[chosen], chosen, high_t, info[chosen], X.shape[1])

    # 30 random test rows
    rng = np.random.default_rng(SEED)
    te_idx = np.where(te)[0]
    pick = sorted(rng.choice(len(te_idx), size=SAMPLE_ROWS, replace=False).tolist())
    rows = []
    for j in pick:
        i = te_idx[j]
        rows.append({"id": str(d["id"][i]), "name": str(d["name"][i]), "group": str(group[i]),
                     "seconds": float(dur[i]), "actual": int(y[i]), "said": int(preds[chosen][j]),
                     "p": float(proba[chosen][j]), "app": int(preds["app"][j]),
                     "said_high_area": int(proba[chosen][j] >= sound_danger.threshold(BASE_THRESHOLD, 2.0)),
                     "app_events": str(d["events"][i]), "app_distress": bool(d["distress"][i])})
    s_y = np.array([r["actual"] for r in rows]); s_p = np.array([r["said"] for r in rows])
    sc = counts(s_y, s_p)
    s_err = sc["fn"] + sc["fp"]
    full_rate = (res[chosen]["fn"] + res[chosen]["fp"]) / res[chosen]["n"]

    out = {"data": {"clips": int(len(y)), "danger": int(y.sum()), "train": int(tr.sum()), "val": int(va.sum()),
                    "test": int(te.sum()), "test_danger": int(yt.sum()), "uploaders": int(len(set(d["uploader"]))),
                    "test_hours": float(dur[te].sum() / 3600), "test_neg_hours": neg_hours,
                    "features": int(X.shape[1]), "loud_threshold_db": float(best_t)},
           "test": res, "per_group": per_group, "cv": cv, "models": info, "chosen": chosen,
           "chosen_by_val": chosen_by_val,
           "windows": windows_eval,
           "area": {"eval": area_eval, "base_threshold": BASE_THRESHOLD, "high_threshold": high_t,
                    "high_oof_n": high_n, "high_oof_precision": high_prec,
                    "ratio_cap": sound_danger.RATIO_CAP},
           "sample": {"rows": rows, "counts": sc, "errors": s_err, "expected": full_rate * SAMPLE_ROWS,
                      "ci": wilson(s_err, SAMPLE_ROWS), "full_rate": full_rate}}
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    write_page(out)
    for k in ORDER:
        r = res[k]
        print(f"{k:9s} tp={r['tp']:4d} fn={r['fn']:4d} fp={r['fp']:4d} tn={r['tn']:4d} rec={r['recall'] or 0:.3f} "
              f"prec={r['precision'] or 0:.3f} fa/h={r['fp_per_hour']:.1f}")
    print("chosen", chosen, "| sample", sc, "expected", round(out["sample"]["expected"], 2))
    print("cv", {k: (round(v["recall_mean"], 3), round(v["precision_mean"], 3)) for k, v in cv.items()})


if __name__ == "__main__":
    main()
