# -*- coding: utf-8 -*-
"""
M3: three models vs. the baseline and our rule, on one held-out test set.

Question: will a statistical area be high-risk in 2025 (high_risk_2025)?
Features come from 2023-2024 only (no 2025 column is used, see CLAUDE.md "Analysis conventions").

Protocol (split, features, tuning and threshold were fixed before looking at test results):
- Split unit = statistical area (one row per area). 70% train / 30% test, stratified by the answer,
  random_state=42. The test rows are never used for fitting, tuning or choosing a threshold.
- Each model's hyperparameters are chosen by 5-fold stratified CV on the train rows only, scored by F2
  (recall weighted twice as much as precision, because a missed dangerous area is the costlier error).
- All models use class_weight="balanced" and the default 0.5 probability threshold.
- The two rules have no parameters (threshold 2 comes from the definition of the answer), so they are
  simply applied to the same test rows.
- Choice rule (the principle was fixed in advance; the numeric margin below was written down after the first
  run, and the page says so): a model replaces our rule only if it is clearly better: fewer misses (FN) on the test, or the
  same misses and at least 3 fewer false alarms (a 1-2 area difference out of ~159 test rows is noise), and it
  must not miss more than the rule in the leave-one-city-out check. Otherwise the simpler option (the rule) wins.
- Robustness check: leave-one-city-out on all 530 areas (each area is predicted exactly once by a model
  that never saw its city; hyperparameters stay the ones chosen on the train split).

Run from anywhere:  python m3/compare_models.py
Writes: m3/results.json and docs/crime.html (the audio model is the main page, docs/index.html)
"""
import html
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import fbeta_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.metrics import make_scorer

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "dashboard" / "data" / "cleaned.csv"
OUT_JSON = ROOT / "m3" / "results.json"
OUT_HTML = ROOT / "docs" / "crime.html"

SEED = 42
TEST_SIZE = 0.30
SAMPLE_ROWS = 30
TARGET = "high_risk_2025"

# 2023-2024 only. Ratios are to the city median of the same year (rate per resident, not raw counts).
FEATURES = ["log_ratio_2023", "log_ratio_2024", "log_ratio_mean", "log_ratio_max", "ratio_change",
            "log_pop", "log_cases_2024", "is_visitor_area", "is_small_pop"]
FEATURE_HE = {
    "log_ratio_2023": "log יחס לחציון העיר 2023", "log_ratio_2024": "log יחס לחציון העיר 2024",
    "log_ratio_mean": "log ממוצע היחס בשתי השנים", "log_ratio_max": "log היחס המקסימלי בשתי השנים",
    "ratio_change": "שינוי ביחס 2023→2024", "log_pop": "log אוכלוסייה", "log_cases_2024": "log תיקים 2024",
    "is_visitor_area": "אזור מבקרים", "is_small_pop": "אוכלוסייה קטנה",
}


def load():
    d = pd.read_csv(DATA, encoding="utf-8-sig")
    d["log_ratio_2023"] = np.log(d["ratio_2023"])
    d["log_ratio_2024"] = np.log(d["ratio_2024"])
    d["log_ratio_mean"] = np.log((d["ratio_2023"] + d["ratio_2024"]) / 2)
    d["log_ratio_max"] = np.log(np.maximum(d["ratio_2023"], d["ratio_2024"]))
    d["ratio_change"] = d["ratio_2024"] - d["ratio_2023"]
    d["log_pop"] = np.log(d["pop"])
    d["log_cases_2024"] = np.log1p(d["cases_2024"])
    return d


# ---------- the baseline and the rules (no parameters) ----------
def rule_majority(d):
    return np.zeros(len(d), int)


def rule_persistence(d):
    return (d["ratio_2024"] >= 2).astype(int).to_numpy()


def rule_either_year(d):
    return ((d["ratio_2023"] >= 2) | (d["ratio_2024"] >= 2)).astype(int).to_numpy()


# ---------- the three models ----------
F2 = make_scorer(fbeta_score, beta=2, zero_division=0)


def model_specs():
    return {
        "logreg": (make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=5000)),
                   {"logisticregression__C": [0.01, 0.03, 0.1, 0.3, 1, 3, 10]}),
        "tree": (DecisionTreeClassifier(class_weight="balanced", random_state=SEED),
                 {"max_depth": [1, 2, 3, 4, 5, 6], "min_samples_leaf": [1, 3, 5, 10, 20]}),
        "forest": (RandomForestClassifier(n_estimators=200, class_weight="balanced_subsample",
                                          random_state=SEED, n_jobs=1),
                   {"max_depth": [3, 5, None], "min_samples_leaf": [1, 3, 5, 10],
                    "max_features": ["sqrt", 0.5]}),
    }


def fit_tuned(name, X, y):
    est, grid = model_specs()[name]
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    gs = GridSearchCV(est, grid, scoring=F2, cv=cv, n_jobs=-1, refit=True)
    gs.fit(X, y)
    return gs.best_estimator_, gs.best_params_, float(gs.best_score_)


def counts(y, p):
    y = np.asarray(y, int)
    p = np.asarray(p, int)
    tp = int(((y == 1) & (p == 1)).sum())
    fn = int(((y == 1) & (p == 0)).sum())
    fp = int(((y == 0) & (p == 1)).sum())
    tn = int(((y == 0) & (p == 0)).sum())
    n = len(y)
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn, "n": n, "flagged": tp + fp,
            "recall": tp / (tp + fn) if tp + fn else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "accuracy": (tp + tn) / n}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


NAMES = {
    "majority": "Baseline: תמיד \"לא מסוכן\"",
    "persistence": "כלל ההתמדה: יחס 2024 לפחות 2",
    "either": "הכלל שלנו (2.12): יחס 2023 או 2024 לפחות 2",
    "logreg": "Logistic Regression",
    "tree": "Decision Tree (עץ החלטה)",
    "forest": "Random Forest",
}
KIND = {"majority": "baseline", "persistence": "rule", "either": "rule",
        "logreg": "model", "tree": "model", "forest": "model"}
RULES = {"majority": rule_majority, "persistence": rule_persistence, "either": rule_either_year}
MODELS = ["logreg", "tree", "forest"]
ORDER = ["majority", "persistence", "either", "logreg", "tree", "forest"]
RULE = "either"   # our rule from 2.12 (baseline.md, section 3)


def main():
    d = load()
    y_all = d[TARGET].to_numpy()
    tr, te = train_test_split(d, test_size=TEST_SIZE, stratify=y_all, random_state=SEED)
    tr, te = tr.copy(), te.copy()

    preds, proba, info, fitted = {}, {}, {}, {}
    for k, f in RULES.items():
        preds[k] = f(te)
    for m in MODELS:
        est, params, cv_f2 = fit_tuned(m, tr[FEATURES], tr[TARGET])
        fitted[m] = est
        preds[m] = est.predict(te[FEATURES]).astype(int)
        proba[m] = est.predict_proba(te[FEATURES])[:, 1]
        info[m] = {"params": {k: (v if not isinstance(v, (np.floating,)) else float(v)) for k, v in params.items()},
                   "cv_f2_train": cv_f2}
        if m == "logreg":
            lr = est.named_steps["logisticregression"]
            info[m]["coef"] = dict(zip(FEATURES, map(float, lr.coef_[0])))
        if m == "tree":
            info[m]["text"] = export_text(est, feature_names=FEATURES, decimals=3)
            info[m]["depth"] = int(est.get_depth())
            info[m]["root_feature"] = FEATURES[est.tree_.feature[0]] if est.tree_.feature[0] >= 0 else None
            info[m]["root_threshold"] = float(est.tree_.threshold[0])
        if m == "forest":
            info[m]["importance"] = dict(zip(FEATURES, map(float, est.feature_importances_)))

    res = {k: counts(te[TARGET], preds[k]) for k in ORDER}

    # Errors of each candidate: are they near the threshold (ratio_2024 in [1.5, 2.5])?
    near = te["ratio_2024"].between(1.5, 2.5).to_numpy()
    for k in ORDER:
        err = preds[k] != te[TARGET].to_numpy()
        res[k]["errors_near_threshold"] = int((err & near).sum())
        res[k]["errors_total"] = int(err.sum())
    n_near = int(near.sum())

    simplicity = {"logreg": 0, "tree": 1, "forest": 2}
    best_model = min(MODELS, key=lambda k: (res[k]["fn"], res[k]["fp"], simplicity[k]))

    # Robustness: leave-one-city-out on all 530 areas (same hyperparameters, refit on the other 9 cities).
    loco = {k: np.zeros(len(d), int) for k in ORDER}
    for k, f in RULES.items():
        loco[k] = f(d)
    for city in sorted(d["city"].unique()):
        mask = (d["city"] == city).to_numpy()
        for m in MODELS:
            est = clone(fitted[m]).fit(d.loc[~mask, FEATURES], d.loc[~mask, TARGET])
            loco[m][mask] = est.predict(d.loc[mask, FEATURES]).astype(int)
    res_loco = {k: counts(y_all, loco[k]) for k in ORDER}

    # Choice (see the docstring): the model must clearly beat our rule, otherwise the rule stays.
    t, r = res[best_model], res[RULE]
    clearly_better = ((t["fn"] < r["fn"] or (t["fn"] == r["fn"] and t["fp"] <= r["fp"] - 3))
                      and res_loco[best_model]["fn"] <= res_loco[RULE]["fn"])
    chosen = best_model if clearly_better else RULE

    # 30 random test rows (fixed seed), what was vs. what the chosen option said.
    sample = te.sample(n=SAMPLE_ROWS, random_state=SEED)
    pos = [te.index.get_loc(i) for i in sample.index]
    rows = []
    for i, (_, r) in zip(pos, sample.iterrows()):
        actual = int(r[TARGET])
        said = int(preds[chosen][i])
        said_best = int(preds[best_model][i])
        rows.append({"city": r["city"], "area": r["area_name"], "pop": int(r["pop"]),
                     "ratio_2023": float(r["ratio_2023"]), "ratio_2024": float(r["ratio_2024"]),
                     "ratio_2025": float(r["ratio_2025"]), "actual": actual, "said": said,
                     "said_best_model": said_best,
                     "p_best_model": float(proba[best_model][i]) if best_model in proba else None})
    s_y = np.array([r["actual"] for r in rows])
    s_p = np.array([r["said"] for r in rows])
    res_sample = counts(s_y, s_p)
    s_err = res_sample["fn"] + res_sample["fp"]
    full_err_rate = (res[chosen]["fn"] + res[chosen]["fp"]) / res[chosen]["n"]

    out = {
        "data": {"rows": len(d), "positives": int(y_all.sum()), "train_rows": len(tr), "test_rows": len(te),
                 "train_pos": int(tr[TARGET].sum()), "test_pos": int(te[TARGET].sum()),
                 "test_near_threshold": n_near, "seed": SEED, "test_size": TEST_SIZE},
        "features": FEATURES,
        "test": res, "loco": res_loco, "models": info,
        "chosen": chosen, "best_model": best_model, "rule": RULE, "clearly_better": bool(clearly_better),
        "sample": {"rows": rows, "counts": res_sample, "errors": s_err,
                   "expected_errors": full_err_rate * SAMPLE_ROWS,
                   "err_ci": wilson(s_err, SAMPLE_ROWS),
                   "full_err_rate": full_err_rate},
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(render(out), encoding="utf-8")
    print(json.dumps({k: {x: res[k][x] for x in ("tp", "fn", "fp", "tn")} for k in ORDER}, indent=0))
    print("LOCO", json.dumps({k: {x: res_loco[k][x] for x in ("tp", "fn", "fp", "tn")} for k in ORDER}))
    print("chosen", chosen, "best_model", best_model, {m: info[m]["params"] for m in MODELS})
    print("sample", res_sample, "expected errors", out["sample"]["expected_errors"])


# ---------------------------------------------------------------- page
def pct(x):
    return "–" if x is None else f"{100 * x:.1f}%"


def esc(s):
    return html.escape(str(s))


def render(o):
    from m3_page import render_page  # noqa: E402 (kept separate so the analysis stays readable)
    return render_page(o, NAMES, KIND, ORDER, FEATURE_HE, pct, esc)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
