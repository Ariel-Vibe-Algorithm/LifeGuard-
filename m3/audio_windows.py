# -*- coding: utf-8 -*-
"""
M3 audio, step 1b: the same clips cut the way the app listens - 1.5 s windows, each run through YAMNet on its own.

Why: the model is trained on whole-clip summaries (m3/audio_extract.py), but the continuous listener
(hazard_monitor.process) decides on every 1.5 s window separately. False alarms per hour of audio must be counted
per window, not per clip, or a 30 s clip of laughter counts as one decision instead of twenty.

Windowing is identical to hazard_monitor.process: non-overlapping 1.5 s windows; a last window shorter than half a
window is dropped (unless it is the only one); a window shorter than one YAMNet frame (0.975 s) is zero-padded.
Per window: mean + max of its YAMNet embeddings (2 x 1024), the exact input sound_danger.clip_features builds.

Usage (needs numpy, scipy and ai_edge_litert, e.g. Python 3.11):
    python m3/audio_windows.py --data <research_data> --features <features.npz from audio_extract.py> --out <windows.npz>
"""
import argparse
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WIN = 24000
FRAME = 15600
_W = {}


def _init():
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    from research_tools import yamnet_detector as Y
    _W["Y"], _W["yam"] = Y, Y.Yamnet()


def windows(x):
    """hazard_monitor.process windowing."""
    wins = [x[i:i + WIN] for i in range(0, len(x), WIN)]
    if len(wins) > 1 and len(wins[-1]) < WIN // 2:
        wins.pop()
    return [np.pad(w, (0, FRAME - len(w))) if len(w) < FRAME else w for w in wins]


def _one(item):
    from scipy.io import wavfile
    cid, path = item
    try:
        sr, x = wavfile.read(path)
        x = x.astype(np.float32) / 32768.0 if x.dtype == np.int16 else x.astype(np.float32)
        if x.ndim > 1:
            x = x.mean(axis=1)
        x = _W["Y"].to_16k(x, sr)
        feats = []
        for w in windows(x):
            _, emb = _W["yam"].analyze(w, 16000)
            feats.append(np.concatenate([emb.mean(axis=0), emb.max(axis=0)]))
        return cid, np.stack(feats).astype(np.float16), None
    except Exception as e:  # noqa: BLE001 - reported, the clip is skipped
        return cid, None, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--features", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    ids = [str(i) for i in np.load(a.features, allow_pickle=False)["id"]]   # same clips, same order as the features
    fs = Path(a.data) / "audio" / "freesound" / "audio"
    items = [(cid, str(fs / f"{cid}.wav")) for cid in ids]
    print(f"{len(items)} clips, {a.workers} workers", flush=True)
    res, errors, t0 = {}, [], time.time()
    with Pool(a.workers, initializer=_init) as pool:
        for n, (cid, f, err) in enumerate(pool.imap_unordered(_one, items, chunksize=8), 1):
            if err:
                errors.append((cid, err))
            else:
                res[cid] = f
            if n % 500 == 0:
                print(f"{n}/{len(items)}  {time.time() - t0:.0f}s", flush=True)
    keep = [cid for cid in ids if cid in res]
    counts = np.array([len(res[c]) for c in keep], np.int32)
    np.savez_compressed(a.out, id=np.array(keep), n_windows=counts, win=np.concatenate([res[c] for c in keep]))
    print(f"done: {len(keep)} clips, {int(counts.sum())} windows, {len(errors)} errors, {time.time() - t0:.0f}s")
    for e in errors[:10]:
        print("  error", e)


if __name__ == "__main__":
    main()
