"""M3 model v1: predict high_risk_2025 from 2023-2024 features, compared with the three baselines.

Run from the repo root:
    python model/train.py

Evaluation: leave-one-city-out. For each of the 10 cities, the model is trained on the other 9 and
predicts that city. Every area gets a prediction from a model that never saw it (or its city), so the
results are on the same 530 areas as the baselines in baseline.md.

The decision threshold is chosen inside the training cities only (inner leave-one-city-out on the
9 training cities), never on the test city. Criterion: F2 (recall weighted twice as much as
precision), because a miss is the costly error (baseline.md, section 4).

Prints a report and writes model/results.json. No 2025 column is used as a feature.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "dashboard" / "data" / "cleaned.csv"
OUT = Path(__file__).resolve().parent / "results.json"
Y = "high_risk_2025"
THRESHOLD_RULE = 2.0
SEED = 0


def features(df: pd.DataFrame) -> pd.DataFrame:
    """2023-2024 only. Any column with 2025 in it is the answer year and is never used."""
    x = pd.DataFrame({
        "ratio_2023": df["ratio_2023"],
        "ratio_2024": df["ratio_2024"],
        "log_ratio_2023": np.log1p(df["ratio_2023"]),
        "log_ratio_2024": np.log1p(df["ratio_2024"]),
        "ratio_max": df[["ratio_2023", "ratio_2024"]].max(axis=1),
        "ratio_min": df[["ratio_2023", "ratio_2024"]].min(axis=1),
        "ratio_change": df["ratio_2024"] - df["ratio_2023"],
        "log_pop": np.log(df["pop"]),
        "log_cases_2024": np.log1p(df["cases_2024"]),
        "is_visitor_area": df["is_visitor_area"],
        "is_small_pop": df["is_small_pop"],
    })
    assert not any("2025" in c for c in x.columns), "2025 column used as a feature"
    return x


MODELS = {
    "logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0)),
    "gradient_boosting": lambda: HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05,
                                                                 min_samples_leaf=20, random_state=SEED),
}


def scores(y: np.ndarray, pred: np.ndarray) -> dict:
    tp = int(((pred == 1) & (y == 1)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    return {"TP": tp, "FN": fn, "FP": fp, "TN": tn,
            "recall": tp / (tp + fn) if tp + fn else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "accuracy": (tp + tn) / len(y)}


def f2(y: np.ndarray, pred: np.ndarray) -> float:
    s = scores(y, pred)
    r, p = s["recall"] or 0.0, s["precision"] or 0.0
    return 0.0 if r + p == 0 else 5 * p * r / (4 * p + r)


def oof_proba(make, x: pd.DataFrame, y: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Out-of-fold probabilities, one fold per city."""
    proba = np.zeros(len(y))
    for g in np.unique(groups):
        test = groups == g
        m = make().fit(x[~test], y[~test])
        proba[test] = m.predict_proba(x[test])[:, 1]
    return proba


def pick_threshold(y: np.ndarray, proba: np.ndarray) -> float:
    grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
    best = max(grid, key=lambda t: (f2(y, (proba >= t).astype(int)), -t))
    return float(best)


def evaluate(name: str, make, x: pd.DataFrame, y: np.ndarray, groups: np.ndarray) -> tuple[np.ndarray, list]:
    pred = np.zeros(len(y), dtype=int)
    thresholds = []
    for g in np.unique(groups):
        test = groups == g
        xtr, ytr, gtr = x[~test], y[~test], groups[~test]
        thr = pick_threshold(ytr, oof_proba(make, xtr, ytr, gtr))     # chosen on the 9 training cities only
        m = make().fit(xtr, ytr)
        pred[test] = (m.predict_proba(x[test])[:, 1] >= thr).astype(int)
        thresholds.append({"test_city": str(g), "threshold": thr})
    return pred, thresholds


def main() -> None:
    df = pd.read_csv(DATA)
    y = df[Y].to_numpy()
    x = features(df)
    groups = df["city"].to_numpy()
    band = ((df["ratio_2024"] >= 1.5) & (df["ratio_2024"] < 2.5)).to_numpy()

    rows = {
        "always_no": np.zeros(len(y), dtype=int),
        "persistence_2024": (df["ratio_2024"] >= THRESHOLD_RULE).astype(int).to_numpy(),
        "either_year_2023_2024": ((df["ratio_2023"] >= THRESHOLD_RULE) |
                                  (df["ratio_2024"] >= THRESHOLD_RULE)).astype(int).to_numpy(),
    }
    thresholds = {}
    for name, make in MODELS.items():
        rows[name], thresholds[name] = evaluate(name, make, x, y, groups)

    report = {"n": len(y), "positives": int(y.sum()), "band_n": int(band.sum()),
              "evaluation": "leave-one-city-out; threshold chosen by F2 on the 9 training cities",
              "features": list(x.columns), "results": {}, "thresholds": thresholds}
    print(f"{len(y)} areas, {int(y.sum())} high-risk in 2025. Leave-one-city-out.\n")
    print(f"{'rule / model':26s} {'TP':>3} {'FN':>3} {'FP':>3} {'recall':>7} {'prec':>6} {'acc':>6} | near-threshold (72): FN FP")
    for name, pred in rows.items():
        s, sb = scores(y, pred), scores(y[band], pred[band])
        report["results"][name] = {"all": s, "near_threshold": sb}
        fmt = lambda v: "  -   " if v is None else f"{v:6.1%}"  # noqa: E731
        print(f"{name:26s} {s['TP']:>3} {s['FN']:>3} {s['FP']:>3} {fmt(s['recall']):>7} {fmt(s['precision'])} "
              f"{s['accuracy']:6.1%} |                     {sb['FN']:>2} {sb['FP']:>2}")
    for name in MODELS:
        t = [d["threshold"] for d in thresholds[name]]
        print(f"\n{name}: threshold per test city {min(t):.2f}-{max(t):.2f}")
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwritten: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
