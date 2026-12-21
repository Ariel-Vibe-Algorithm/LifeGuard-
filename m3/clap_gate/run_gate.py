# -*- coding: utf-8 -*-
"""m3/clap_gate/run_gate.py - the YAMNet gate before CLAP (PREREG.json, fixed before this ran). Research python
(system 3.14 + sklearn, the exp_r95 helpers; research_data/ is not in git). Writes RESULT.json and gate_head.json
(the gate the phone uses: mean/scale/coef/intercept/threshold) only if the preregistered criteria pass."""
import hashlib
import json
import os
import pickle
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PRE = json.load(open(os.path.join(HERE, "PREREG.json"), encoding="utf-8"))
assert hashlib.sha256(open(os.path.join(HERE, "PREREG.json"), "rb").read()).hexdigest() == \
    open(os.path.join(HERE, "PREREG.lock"), encoding="utf-8").read().split()[0], "PREREG.json changed"
E = os.environ.get("LG_EXP_R95", "C:/Users/admin/Downloads/LifeGuard_Windows_Refresh/lifeguard/research_data/exp_r95")
sys.dont_write_bytecode = True
sys.argv = sys.argv[:1]
sys.path.insert(0, E + "/robust")
cwd = os.getcwd(); os.chdir(E + "/robust")
import robeval as R  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
os.chdir(cwd)

T_CHECK, T_HIGH = -0.5523834548324944, 0.8871597124770876
M = R.M
wins = pickle.load(open(E + "/robust/oof/base_main.pkl", "rb"))["wins"]
d = np.load(E + "/data/audio_windows.npz")
off = np.r_[0, np.cumsum(d["n_windows"])]
row = {str(c): i for i, c in enumerate(d["id"])}
ids = [str(c) for c in M.ids]
Y = [d["win"][off[row[c]]:off[row[c] + 1]].astype(np.float32) for c in ids]
assert all(len(Y[i]) == len(wins[i]) for i in range(len(ids)))
keep = R.POS | R.NEG
upl = np.asarray(M.upl)
half = np.array([int(hashlib.sha256(str(u).encode()).hexdigest(), 16) % 2 for u in upl])
dev = np.where(keep & (half == 0))[0]
ev = np.where(keep & (half == 1))[0]
ypos = R.POS


def stack(idx):
    X = np.vstack([Y[i] for i in idx])
    y = np.concatenate([np.full(len(Y[i]), int(ypos[i])) for i in idx])
    clip = np.concatenate([np.full(len(Y[i]), i) for i in idx])
    return X, y, clip


def fit(X, y):
    sc = StandardScaler().fit(X)
    lr = LogisticRegression(C=0.01, class_weight="balanced", max_iter=2000).fit(sc.transform(X), y)
    return sc, lr


def gate_scores(sc, lr, idx):
    return {i: lr.decision_function(sc.transform(Y[i])) for i in idx}


# dev: out-of-fold gate scores, 5 folds grouped by uploader
groups = np.array([int(hashlib.sha256(("f" + str(upl[i])).encode()).hexdigest(), 16) % 5 for i in dev])
g_dev = {}
for k in range(5):
    tr, te = dev[groups != k], dev[groups == k]
    sc, lr = fit(*stack(tr)[:2])
    g_dev.update(gate_scores(sc, lr, te))


def recall(idx, g, gate, t):
    pos = [i for i in idx if ypos[i]]
    return float(np.mean([bool(((wins[i] >= t) & (gate[i] >= g)).any()) for i in pos]))


def runs(idx, g, gate):
    neg = [i for i in idx if not ypos[i]]
    n = sum(len(wins[i]) for i in neg)
    return float(sum(int((gate[i] >= g).sum()) for i in neg) / n)


base_dev = recall(dev, -np.inf, g_dev, T_CHECK)
cands = np.quantile(np.concatenate([g_dev[i] for i in dev]), np.linspace(0, 0.99, 400))
ok = [g for g in cands if recall(dev, g, g_dev, T_CHECK) >= base_dev - 0.010]
g = float(max(ok))
dev_res = {"recall_check_clap": base_dev, "recall_check_gate": recall(dev, g, g_dev, T_CHECK),
           "recall_high_clap": recall(dev, -np.inf, g_dev, T_HIGH), "recall_high_gate": recall(dev, g, g_dev, T_HIGH),
           "clap_runs_non_danger": runs(dev, g, g_dev), "threshold": g}
print("dev:", json.dumps(dev_res))

sc, lr = fit(*stack(dev)[:2])
g_ev = gate_scores(sc, lr, ev)
res = {"recall_check_clap": recall(ev, -np.inf, g_ev, T_CHECK), "recall_check_gate": recall(ev, g, g_ev, T_CHECK),
       "recall_high_clap": recall(ev, -np.inf, g_ev, T_HIGH), "recall_high_gate": recall(ev, g, g_ev, T_HIGH),
       "clap_runs_non_danger": runs(ev, g, g_ev),
       "clap_runs_danger": float(sum(int((g_ev[i] >= g).sum()) for i in ev if ypos[i]) / sum(len(wins[i]) for i in ev if ypos[i])),
       "n_eval_danger": int(sum(ypos[i] for i in ev)), "n_eval_not": int(sum(not ypos[i] for i in ev)),
       "n_eval_non_danger_windows": int(sum(len(wins[i]) for i in ev if not ypos[i]))}
c = PRE["criteria_eval"]
loss_c = 100 * (res["recall_check_clap"] - res["recall_check_gate"])
loss_h = 100 * (res["recall_high_clap"] - res["recall_high_gate"])
res["checks"] = {"recall_loss_check_points": [loss_c, loss_c <= c["max_recall_loss_check_points"]],
                 "recall_loss_high_points": [loss_h, loss_h <= c["max_recall_loss_high_points"]],
                 "clap_runs_non_danger": [res["clap_runs_non_danger"], res["clap_runs_non_danger"] <= c["max_clap_runs_on_non_danger_windows"]]}
res["pass"] = all(v[1] for v in res["checks"].values())
print("eval:", json.dumps(res))
json.dump({"prereg_sha256": open(os.path.join(HERE, "PREREG.lock")).read().split()[0], "dev": dev_res, "eval": res},
          open(os.path.join(HERE, "RESULT.json"), "w", encoding="utf-8"), indent=1)
if res["pass"]:
    w = (lr.coef_[0] / sc.scale_)                       # gate = w . x + b0 on raw YAMNet features
    b0 = float(lr.intercept_[0] - (lr.coef_[0] * sc.mean_ / sc.scale_).sum())
    json.dump({"kind": "yamnet_gate_lr", "features": "YAMNet window embeddings mean(1024) + max(1024)",
               "coef": [float(v) for v in w], "intercept": b0, "threshold": g, "prereg": "m3/clap_gate/PREREG.json"},
              open(os.path.join(HERE, "gate_head.json"), "w", encoding="utf-8"))
    print("wrote gate_head.json")
