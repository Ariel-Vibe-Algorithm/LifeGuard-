"""M3: three models vs the majority baseline and the team's simple rules, on one fixed test set.

    pip install -r model/requirements-compare.txt
    python model/compare_models.py select   # training areas only: compare, choose, lock -> selection.json
    python model/compare_models.py test     # reads the locked choice, scores the 114 test areas -> test_results.json

Split: baseline.md section 6 (sha256("yeshuv:unit") % 100 < 20 -> test). Features are 2023-2024 only.
Selection metric is F2 (recall weighted over precision), never accuracy: "always not dangerous" gets
about 85% accuracy while finding no dangerous area.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from simple_models import GradientBoosting, Logistic, RandomForest

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "dashboard" / "data" / "cleaned.csv"
SELECTION, RESULTS = HERE / "selection.json", HERE / "test_results.json"
Y = "high_risk_2025"
SEED, REPEATS, FOLDS, SAMPLE = 0, 5, 5, 30
GRID = np.round(np.arange(0.05, 0.951, 0.01), 2)

MODELS = {"logistic": Logistic, "random_forest": RandomForest, "gradient_boosting": GradientBoosting}  # fixed defaults, no tuning
RULES = {
    "always_no": lambda d: np.zeros(len(d), dtype=int),
    "rule_2024": lambda d: (d["ratio_2024"] >= 2).astype(int).to_numpy(),
    "rule_either_year": lambda d: ((d["ratio_2023"] >= 2) | (d["ratio_2024"] >= 2)).astype(int).to_numpy(),
}


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    df = pd.read_csv(DATA, encoding="utf-8-sig")
    bucket = [int(hashlib.sha256(f"{a}:{b}".encode()).hexdigest(), 16) % 100 for a, b in zip(df["yeshuv"], df["unit"])]
    is_test = np.array(bucket) < 20
    train, test = df[~is_test].reset_index(drop=True), df[is_test].reset_index(drop=True)
    got = (len(train), int(train[Y].sum()), len(test), int(test[Y].sum()))
    assert got == (416, 60, 114, 18), f"split differs from baseline.md: {got}"
    return train, test


def features(d: pd.DataFrame) -> np.ndarray:
    x = pd.DataFrame({
        "log_ratio_2023": np.log1p(d["ratio_2023"]),
        "log_ratio_2024": np.log1p(d["ratio_2024"]),
        "ratio_max": d[["ratio_2023", "ratio_2024"]].max(axis=1),
        "ratio_change": d["ratio_2024"] - d["ratio_2023"],
        "log_pop": np.log(d["pop"]),
        "is_visitor_area": d["is_visitor_area"],
    })
    assert not any("2025" in c for c in x.columns)
    return x.to_numpy(dtype=float)


def fbeta2(y: np.ndarray, p: np.ndarray) -> float:
    tp, fp, fn = ((p == 1) & (y == 1)).sum(), ((p == 1) & (y == 0)).sum(), ((p == 0) & (y == 1)).sum()
    return float(5 * tp / (5 * tp + 4 * fn + fp))


def folds(y: np.ndarray, seed: int):
    """Stratified folds: each class is shuffled and dealt out evenly."""
    rng, fold = np.random.default_rng(seed), np.empty(len(y), dtype=int)
    for c in (0, 1):
        idx = rng.permutation(np.flatnonzero(y == c))
        fold[idx] = np.arange(len(idx)) % FOLDS
    return [(np.flatnonzero(fold != k), np.flatnonzero(fold == k)) for k in range(FOLDS)]


def scores(y: np.ndarray, p: np.ndarray) -> dict:
    tp, fp = int(((p == 1) & (y == 1)).sum()), int(((p == 1) & (y == 0)).sum())
    fn, tn = int(((p == 0) & (y == 1)).sum()), int(((p == 0) & (y == 0)).sum())
    return {"TP": tp, "FN": fn, "FP": fp, "TN": tn, "recall": tp / (tp + fn),
            "precision": tp / (tp + fp) if tp + fp else None, "accuracy": (tp + tn) / len(y),
            "f2": fbeta2(y, p)}


def oof(make, x: pd.DataFrame, y: np.ndarray, seed: int) -> np.ndarray:
    out = np.zeros(len(y))
    for a, b in folds(y, seed):
        out[b] = make().fit(x[a], y[a]).proba(x[b])
    return out


def threshold(y: np.ndarray, proba: np.ndarray) -> float:
    return float(max(GRID, key=lambda t: fbeta2(y, (proba >= t).astype(int))))


def select() -> None:
    train, _ = load()
    x, y = features(train), train[Y].to_numpy()
    cv = {name: {**scores(y, rule(train)), "kind": "rule"} for name, rule in RULES.items()}
    for name, make in MODELS.items():
        runs = []
        for r in range(REPEATS):  # nested: the threshold is chosen without the fold being scored
            pred = np.zeros(len(y), dtype=int)
            for a, b in folds(y, r):
                t = threshold(y[a], oof(make, x[a], y[a], r))
                pred[b] = (make().fit(x[a], y[a]).proba(x[b]) >= t).astype(int)
            runs.append(scores(y, pred))
        cv[name] = {k: float(np.mean([s[k] for s in runs])) for k in runs[0]}
        cv[name] |= {"kind": "model", "f2_min": min(s["f2"] for s in runs), "f2_max": max(s["f2"] for s in runs),
                     "threshold": threshold(y, np.mean([oof(make, x, y, r) for r in range(REPEATS)], axis=0))}
    best_model = max(MODELS, key=lambda n: cv[n]["f2"])
    chosen = max(cv, key=lambda n: cv[n]["f2"])
    SELECTION.write_text(json.dumps({"chosen": chosen, "best_model": best_model, "metric": "F2, training areas only",
                                     "train_cv": cv}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(pd.DataFrame(cv).T.to_string())
    print("\nchosen:", chosen, "| best of the three models:", best_model)


def test() -> None:
    sel = json.loads(SELECTION.read_text(encoding="utf-8"))
    train, te = load()
    y = te[Y].to_numpy()
    preds = {name: rule(te) for name, rule in RULES.items()}
    for name, make in MODELS.items():
        proba = make().fit(features(train), train[Y].to_numpy()).proba(features(te))
        preds[name] = (proba >= sel["train_cv"][name]["threshold"]).astype(int)
    table = {name: scores(y, p) for name, p in preds.items()}
    te = te.assign(pred=preds[sel["chosen"]], pred_model=preds[sel["best_model"]])
    sample = te.sample(SAMPLE, random_state=SEED)  # plain random draw, seed fixed in advance
    cols = ["city", "area_name", "ratio_2023", "ratio_2024", "ratio_2025", Y, "pred", "pred_model"]
    RESULTS.write_text(json.dumps({
        "chosen": sel["chosen"], "best_model": sel["best_model"], "n": len(y), "positives": int(y.sum()), "table": table,
        "sample_scores": scores(sample[Y].to_numpy(), sample["pred"].to_numpy()),
        "sample_scores_model": scores(sample[Y].to_numpy(), sample["pred_model"].to_numpy()),
        "sample": sample[cols].to_dict("records"),
        "errors": te.loc[(te[Y] != te["pred"]) | (te[Y] != te["pred_model"]), cols].to_dict("records")}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(pd.DataFrame(table).T.to_string())
    print("\nsample of 30:", scores(sample[Y].to_numpy(), sample["pred"].to_numpy()))


if __name__ == "__main__":
    {"select": select, "test": test}[sys.argv[1]]()
