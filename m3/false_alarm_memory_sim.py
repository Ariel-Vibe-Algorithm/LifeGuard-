# -*- coding: utf-8 -*-
"""m3/false_alarm_memory_sim.py - the false-alarm memory (false_alarm_memory.py), simulated on out-of-fold scores.

Train+val only (no test set touched). A "user" = one negative session: all verified-normal clips of one
(uploader, sound group), played in random order. Without memory a clip alarms if any 1.5 s window scores >= T.
With memory, when a clip alarms the user taps "false alarm" and the fingerprints of the windows that fired are kept
(the SVM's own input space, unit length: sound_danger.window_details). Later windows are suppressed if
cosine >= s AND score < F (safety floor: stronger sounds always alarm). Safety: the same memories are applied to every
verified-danger clip; we count dangers that would now be missed. Users are split by uploader hash into dev
(choose s, F) and eval (report).

    python m3/false_alarm_memory_sim.py check   # T = the "check" threshold (OOF recall 95%)
    python m3/false_alarm_memory_sim.py high    # T = the listener's "high" threshold (m3/clap_export.json)
Writes m3/false_alarm_memory_<level>.json. Research python (needs the exp_r95 helpers; research_data/ is not in git).
"""
import sys, os, pickle, json, hashlib
import numpy as np
sys.dont_write_bytecode = True
LEVEL = (sys.argv[1:] or ["high"])[0]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = os.environ.get("LG_EXP_R95", "C:/Users/admin/Downloads/LifeGuard_Windows_Refresh/lifeguard/research_data/exp_r95")
sys.argv = ['x']
sys.path.insert(0, E + "/robust"); os.chdir(E + "/robust")
import robeval as R
M = R.M; P, N = R.POS, R.NEG
o = pickle.load(open('oof/base_main.pkl', 'rb')); Wsc = o['wins']
if LEVEL == "check":
    T = R.thr(np.array([w.max() for w in Wsc])[P], 0.95)
else:
    T = json.load(open(os.path.join(REPO, "m3", "clap_export.json"), encoding="utf-8"))["high"]["threshold"]
H = np.load(E + "/robust/final/final_base.npz"); mu, sd = H["mu"].astype(np.float64), H["sd"].astype(np.float64)
emb = {}
for f in ("windows/clapwin_mainpos.npz", "emb_agent/clap_winonly_mainneg.npz"):
    d = np.load(E + "/" + f); off = np.r_[0, np.cumsum(d["n_windows"])]
    for i, c in enumerate(d["id"]):
        emb[str(c)] = d["win_emb"][off[i]:off[i + 1]].astype(np.float64)
ids = [str(c) for c in M.ids]
def space(A):                                   # the SVM's own input space, unit length
    x = (np.sign(A) * np.sqrt(np.abs(A)) - mu) / sd
    return x / np.linalg.norm(x, axis=1, keepdims=True)
X = [space(emb[c]) for c in ids]
assert all(len(X[i]) == len(Wsc[i]) for i in range(len(ids))), "window counts differ"
upl, G = np.asarray(M.upl), np.asarray(M.grp)
half = lambda u: int(hashlib.sha256(str(u).encode()).hexdigest(), 16) % 2      # 0 = dev, 1 = eval
from collections import defaultdict
sess = defaultdict(list)
for i in np.where(N)[0]: sess[(upl[i], G[i])].append(i)
sess = {k: v for k, v in sess.items() if len(v) >= 2}
pos = np.where(P)[0]
rng = np.random.default_rng(0)
order = {k: list(rng.permutation(v)) for k, v in sess.items()}

def run(keys, s, F):
    base_fp = mem_fp = n_later = 0; lost = []; lost_same = []
    for k in keys:
        mem = []; first = True
        for i in order[k]:
            sc, x = Wsc[i], X[i]
            fire0 = sc >= T
            if mem:
                Mm = np.vstack(mem); sim = (x @ Mm.T).max(1)
                fire = fire0 & ~((sim >= s) & (sc < F))
            else:
                fire = fire0
            if not first:
                n_later += 1; base_fp += fire0.any(); mem_fp += fire.any()
            if fire.any():
                mem.extend(x[fire]); first = False
            elif not first:
                pass
            if fire.any() or not first:
                first = False
        if mem:
            Mm = np.vstack(mem); cnt = 0; cnt_same = []
            for j in pos:
                if half(upl[j]) != half(k[0]): continue
                sc, x = Wsc[j], X[j]
                if not (sc >= T).any(): continue
                ok = (sc >= T) & ~(((x @ Mm.T).max(1) >= s) & (sc < F))
                miss = not ok.any()
                cnt += miss
                if upl[j] == k[0]: cnt_same.append(miss)
            lost.append(cnt); lost_same += cnt_same
    n_pos_half = sum(1 for j in pos if (Wsc[j] >= T).any() and half(upl[j]) == half(keys[0][0])) if keys else 1
    return {"sessions": len(keys), "later_clips": n_later, "fp_later_without": base_fp / max(1, n_later),
            "fp_later_with": mem_fp / max(1, n_later),
            "danger_lost_per_user_mean": float(np.mean(lost)) / n_pos_half if lost else 0.0,
            "danger_lost_per_user_max": float(np.max(lost)) / n_pos_half if lost else 0.0,
            "same_uploader_danger_lost": (float(np.mean(lost_same)), len(lost_same)) if lost_same else None}

dev = [k for k in sess if half(k[0]) == 0]; ev = [k for k in sess if half(k[0]) == 1]
grid = []
for s in (0.6, 0.7, 0.8, 0.85, 0.9):
    for F in (0.5, 0.887, 1.3, 9.9):
        r = run(dev, s, F); r.update(s=s, F=F); grid.append(r)
        print(f"dev s={s} F={F}: FP later {r['fp_later_without']:.3f} -> {r['fp_later_with']:.3f} | danger lost mean {r['danger_lost_per_user_mean']:.4f} max {r['danger_lost_per_user_max']:.3f} | same uploader {r['same_uploader_danger_lost']}", flush=True)
ok = [r for r in grid if r["danger_lost_per_user_mean"] <= 0.005 and r["danger_lost_per_user_max"] <= 0.03]
# ties on dev (equal false alarms): the stricter similarity, which hides less real danger
best = min(ok, key=lambda r: (r["fp_later_with"], -r["s"], r["F"]))
print("CHOSEN on dev:", best["s"], best["F"])
r = run(ev, best["s"], best["F"]); r.update(s=best["s"], F=best["F"])
print("EVAL:", json.dumps(r))
json.dump({"level": LEVEL, "T": T, "grid_dev": grid, "eval": r},
          open(os.path.join(REPO, "m3", f"false_alarm_memory_{LEVEL}.json"), "w", encoding="utf-8"), indent=1, default=str)
