# -*- coding: utf-8 -*-
"""ONE-SHOT final test of the round-2 sound-danger model (see PREREG.json; this file's sha256 is in it).
Phase 'extract': CLAP window embeddings for fresh2 (1,500 Freesound clips, 16 kHz) and fresh2_danger (444 local clips,
  resampled to 16 kHz first), with exactly the training recipe of windows/extract_clapwin.py (app 1.5 s windows,
  16 -> 48 kHz resample_poly(3,1), HF ClapProcessor repeat-pad, pooled 768-d embedding). Reads no labels.
Phase 'score': verifies PREREG hashes, scores with robust/final/final_base.npz (numpy RBF-SVM, threshold stored in the file),
  then reads labels and writes RESULT.json. Run once.
Usage: python run_final.py extract [workers] [threads]   (venv_models python)
       python run_final.py score                         (system python 3.14: numpy/scipy/sklearn)"""
import hashlib, json, math, os, sys, time
import numpy as np
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
E = os.path.dirname(HERE)
F2, FD = E + "/fresh2", E + "/fresh2_danger"
PARTS = HERE + "/parts"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()


def items():
    out = []
    for l in open(F2 + "/manifest.jsonl", encoding="utf-8"):
        d = json.loads(l); out.append(("f2:" + str(d["id"]), F2 + f"/audio/{d['id']}.wav"))
    for l in open(FD + "/manifest.jsonl", encoding="utf-8"):
        d = json.loads(l); out.append(("fd:" + d["path"], FD + "/" + d["path"]))
    return out


def _read16(path):
    from math import gcd
    from scipy.io import wavfile
    from scipy.signal import resample_poly
    sr, x = wavfile.read(path)
    x = x.astype(np.float32) / 32768.0 if x.dtype == np.int16 else (
        x.astype(np.float32) / 2147483648.0 if x.dtype == np.int32 else x.astype(np.float32))
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != 16000:
        g = gcd(16000, sr); x = resample_poly(x, 16000 // g, sr // g).astype(np.float32)
    return x


def _one(item):
    sys.path.insert(0, E + "/windows"); sys.path.insert(0, E + "/emb_agent")
    import extract_clapwin as X, common
    from scipy.signal import resample_poly
    cid, path = item
    ws = [resample_poly(w, 3, 1).astype(np.float32) for w in common.app_windows(_read16(path))]
    out = [X._run(ws[k:k + 8]) for k in range(0, len(ws), 8)]
    return cid, np.concatenate([o[0] for o in out]).astype(np.float16), len(ws)


def _init(threads):
    sys.path.insert(0, E + "/windows"); sys.path.insert(0, E + "/emb_agent")
    import extract_clapwin as X
    X._init(threads)


def extract(workers, threads):
    from multiprocessing import Pool
    its = items(); os.makedirs(PARTS, exist_ok=True)
    chunks = [its[i:i + 100] for i in range(0, len(its), 100)]
    t0 = time.time()
    print("extract", len(its), "clips,", len(chunks), "chunks,", workers, "x", threads, flush=True)
    with Pool(workers, initializer=_init, initargs=(threads,)) as pool:
        for ci, ch in enumerate(chunks):
            fn = f"{PARTS}/part_{ci:03d}.npz"
            if os.path.exists(fn):
                continue
            res = {r[0]: r for r in pool.imap_unordered(_one, ch, chunksize=1)}
            ids = [c for c, _ in ch]
            np.savez(fn[:-4] + ".tmp.npz", id=np.array(ids), n_windows=np.array([res[c][2] for c in ids], np.int32),
                     win_emb=np.concatenate([res[c][1] for c in ids]))
            os.replace(fn[:-4] + ".tmp.npz", fn)
            print(f"chunk {ci + 1}/{len(chunks)} {time.time() - t0:.0f}s", flush=True)
    fs = [np.load(f"{PARTS}/part_{ci:03d}.npz") for ci in range(len(chunks))]
    np.savez(HERE + "/clapwin_final.npz", **{k: np.concatenate([f[k] for f in fs]) for k in fs[0].files})
    print("merged", sum(len(f["id"]) for f in fs), "clips", flush=True)


def wilson(k, n, z=1.959964):
    if n == 0:
        return [float("nan")] * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [c - h, c + h]


def auc(y, s):
    r = np.argsort(np.argsort(s, kind="stable"), kind="stable") + 1.0; n1 = y.sum(); n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def score():
    P = json.load(open(HERE + "/PREREG.json", encoding="utf-8"))
    assert sha(HERE + "/run_final.py") == P["script_sha256"], "script changed after pre-registration"
    assert sha(E + "/robust/final/final_base.npz") == P["model_sha256"], "model changed"
    assert os.system(f'python "{FD}/verify_lock.py"') == 0, "fresh2_danger lock mismatch"
    assert sha(HERE + "/clapwin_final.npz") and True
    z = np.load(E + "/robust/final/final_base.npz")
    T = float(z["threshold"]); assert abs(T - P["threshold"]) < 1e-12
    sv = z["sv"].astype(np.float64); dual = z["dual"].astype(np.float64); sv2 = (sv ** 2).sum(1)

    def dec(A):
        A = A.astype(np.float64); x = (np.sign(A) * np.sqrt(np.abs(A)) - z["mu"]) / z["sd"]
        d2 = sv2[None] - 2 * x @ sv.T + (x ** 2).sum(1)[:, None]
        return np.exp(-float(z["gamma"]) * d2) @ dual + float(z["b"])
    C = np.load(HERE + "/clapwin_final.npz")
    ids = [str(i) for i in C["id"]]; off = np.concatenate([[0], np.cumsum(C["n_windows"])])
    ws = {c: dec(C["win_emb"][off[i]:off[i + 1]]) for i, c in enumerate(ids)}
    ev = {c: float(w.max()) for c, w in ws.items()}
    # ---- labels (read only now) ----
    L = np.load(E + "/verify/labels_verified_fresh2.npz", allow_pickle=True)
    lab = {str(i): (bool(k), int(y)) for i, k, y in zip(L["id"], L["keep"], L["y_ver"])}
    f2 = [c[3:] for c in ids if c.startswith("f2:")]
    f2pos = [c for c in f2 if lab[c][0] and lab[c][1] == 1]; f2neg = [c for c in f2 if lab[c][0] and lab[c][1] == 0]
    fdm = {d["path"]: d for d in (json.loads(l) for l in open(FD + "/manifest.jsonl", encoding="utf-8"))}
    fdpos = [p for p, d in fdm.items() if d["part"] == "danger"]; fdneg = [p for p, d in fdm.items() if d["part"] != "danger"]
    hit = lambda key: ev[key] >= T
    k_f2 = sum(hit("f2:" + c) for c in f2pos); k_fd = sum(hit("fd:" + p) for p in fdpos)
    npos = len(f2pos) + len(fdpos); kpos = k_f2 + k_fd
    rec = kpos / npos; rec_f2 = k_f2 / max(1, len(f2pos)); rec_fd = k_fd / len(fdpos)
    fpr = sum(hit("f2:" + c) for c in f2neg) / len(f2neg)
    prev = P["prev37"]
    p37 = lambda r: prev * r / (prev * r + (1 - prev) * fpr) if r > 0 else 0.0
    hrs = sum(len(ws["f2:" + c]) for c in f2neg) * 1.5 / 3600
    fa_h = sum(int((ws["f2:" + c] >= T).sum()) for c in f2neg) / hrs
    by_part = {}
    for p, d in fdm.items():
        b = by_part.setdefault(d["part"], [0, 0]); b[0] += int(hit("fd:" + p)); b[1] += 1
    y2 = np.array([1] * len(f2pos) + [0] * len(f2neg)); s2 = np.array([ev["f2:" + c] for c in f2pos + f2neg])
    auc_clap = auc(y2, s2)
    # ---- shipped-model comparison on fresh2 (rehearsal recipe: yam_ship fitted on all kept main train+val) ----
    sys.path.insert(0, E + "/windows")
    import wineval as W
    M, IAM = W.M, W.IAM
    gi = np.array([W.GROUPS.index(g) for g in M.grp])
    yw = W.yam_windows()
    Y = np.load(F2 + "/windows.npz", allow_pickle=True); yoff = np.concatenate([[0], np.cumsum(Y["n_windows"])])
    yid = {str(i): k for k, i in enumerate(Y["id"])}
    POS = M.keep & (M.yv == 1)
    oev = np.zeros(len(M.ids))
    for tr, te in M.folds:
        tr = np.asarray(tr); hs = IAM.fit_mc(M.yam[tr], gi[tr], M.upl[tr])
        for j in te:
            oev[j] = IAM.mc_score(yw[j], hs, W.DIDX).max()
    o = np.sort(oev[POS])[::-1]; Ts = float(o[int(math.ceil(0.95 * len(o))) - 1])
    hs = IAM.fit_mc(M.yam, gi, M.upl)
    sev = {c: float(IAM.mc_score(Y["win"][yoff[yid[c]]:yoff[yid[c] + 1]], hs, W.DIDX).max()) for c in f2pos + f2neg}
    s_s = np.array([sev[c] for c in f2pos + f2neg]); auc_ship = auc(y2, s_s)
    rec_s = float(np.mean([sev[c] >= Ts for c in f2pos])); fpr_s = float(np.mean([sev[c] >= Ts for c in f2neg]))
    p37_s = prev * rec_s / (prev * rec_s + (1 - prev) * fpr_s) if rec_s > 0 else 0.0
    crit = {"C1_recall_pooled>=0.95": rec >= 0.95, "C2_p37>=0.59": p37(rec) >= 0.59, "C3_auc_beats_shipped": auc_clap > auc_ship}
    R = dict(threshold=T, n_pos=npos, caught=kpos, recall_pooled=rec, recall_ci95=wilson(kpos, npos),
             recall_fresh2=rec_f2, n_pos_fresh2=len(f2pos), recall_ci95_fresh2=wilson(k_f2, len(f2pos)),
             recall_fresh2_danger=rec_fd, n_pos_fresh2_danger=len(fdpos), recall_ci95_fresh2_danger=wilson(k_fd, len(fdpos)),
             fresh2_neg=len(f2neg), fresh2_ambig_removed=sum(not lab[c][0] for c in f2), fpr_fresh2=fpr,
             p37_pooled=p37(rec), p37_fresh2_only=p37(rec_f2), fa_h_fresh2=fa_h, neg_hours=hrs, auc_fresh2=auc_clap,
             fresh2_danger_flag_rate_by_part=by_part,
             shipped=dict(oof_r95_threshold=Ts, auc_fresh2=auc_ship, recall_fresh2=rec_s, fpr_fresh2=fpr_s, p37_fresh2=p37_s),
             missed_fresh2=[c for c in f2pos if not hit("f2:" + c)], missed_fresh2_danger=[p for p in fdpos if not hit("fd:" + p)],
             criteria=crit, success=all(crit.values()))
    json.dump(R, open(HERE + "/RESULT.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in R.items() if not k.startswith("missed")}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(int(sys.argv[2]) if len(sys.argv) > 2 else 4, int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    else:
        score()
