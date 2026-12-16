# -*- coding: utf-8 -*-
"""
M3 audio, step 1: features + the app's current decision for every Freesound clip.

Input: the Freesound collection gathered through the Freesound API (research_data/audio/freesound:
selection.jsonl + audio/<id>.wav, 16 kHz mono, split train/val/test by uploader). research_data/ is not in git.

For each clip on disk (decision == "selected"):
- YAMNet (TFLite, research/models/yamnet/) frame embeddings -> mean + max over the clip (2 x 1024). This is the
  same clip summary the app's stage-1 heads use (hazard_features.stage1_vector).
- loudness: peak dBFS and the loudest 1.5 s window RMS (dBFS).
- the app's engine as shipped today (audio_intel.analyze, models/*.npz): which sound events it detects and whether
  the distress head fires. This is "our rule": what the app would say about the clip right now.

Usage (needs numpy, scipy and ai_edge_litert, e.g. Python 3.11):
    python m3/audio_extract.py --data <path to research_data> --out <features.npz> [--workers 6]
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DANGER_GROUPS = ("scream", "blow")      # what the app must catch; the other groups are everyday look-alikes
WIN = 24000                              # 1.5 s at 16 kHz, the app's runtime window

_W = {}


def _init():
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    from research_tools import yamnet_detector as Y
    import audio_intel
    assert audio_intel.load(), "audio_intel could not load its models"
    _W["Y"], _W["yam"], _W["ai"] = Y, Y.Yamnet(), audio_intel


def _loudness(x):
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if len(x) <= WIN:
        rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    else:
        hop = WIN // 2
        rms = max(float(np.sqrt(np.mean(x[s:s + WIN] ** 2))) for s in range(0, len(x) - WIN + 1, hop))
    db = lambda v: 20 * np.log10(max(v, 1e-9))  # noqa: E731
    return db(peak), db(rms)


def _one(item):
    from scipy.io import wavfile
    cid, path = item
    try:
        sr, x = wavfile.read(path)
        x = x.astype(np.float32) / 32768.0 if x.dtype == np.int16 else x.astype(np.float32)
        if x.ndim > 1:
            x = x.mean(axis=1)
        x = _W["Y"].to_16k(x, sr)
        if len(x) < 15600:                                   # YAMNet needs 0.975 s; the app pads short input too
            x = np.pad(x, (0, 15600 - len(x)))
        scores, emb = _W["yam"].analyze(x, 16000)
        feat = np.concatenate([emb.mean(axis=0), emb.max(axis=0)]).astype(np.float32)
        peak_db, rms_db = _loudness(x)
        rep = _W["ai"].analyze(x, 16000) or {}
        events = [e["category"] for e in rep.get("events", [])]
        distress = bool((rep.get("distress") or {}).get("detected"))
        app_any = bool(events) or distress
        return cid, feat, (peak_db, rms_db, len(x) / 16000.0), events, distress, app_any, None
    except Exception as e:  # noqa: BLE001 - reported, the clip is skipped
        return cid, None, None, None, None, None, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    fs = Path(a.data) / "audio" / "freesound"
    meta = [json.loads(l) for l in open(fs / "selection.jsonl", encoding="utf-8")]
    meta = [m for m in meta if m.get("decision") == "selected" and m.get("on_disk")]
    items = [(m["id"], str(fs / "audio" / f"{m['id']}.wav")) for m in meta]
    items = [it for it in items if os.path.exists(it[1])]
    by_id = {m["id"]: m for m in meta}
    print(f"{len(items)} clips, {a.workers} workers", flush=True)

    out = {"id": [], "feat": [], "loud": [], "events": [], "distress": [], "app_any": []}
    errors, t0 = [], time.time()
    with Pool(a.workers, initializer=_init) as pool:
        for n, (cid, feat, loud, ev, dist, app_any, err) in enumerate(pool.imap_unordered(_one, items, chunksize=8), 1):
            if err:
                errors.append((cid, err))
            else:
                out["id"].append(cid); out["feat"].append(feat); out["loud"].append(loud)
                out["events"].append("|".join(ev)); out["distress"].append(dist); out["app_any"].append(app_any)
            if n % 250 == 0:
                print(f"{n}/{len(items)}  {time.time() - t0:.0f}s", flush=True)

    ids = out["id"]
    np.savez_compressed(
        a.out, id=np.array(ids), feat=np.stack(out["feat"]), loud=np.array(out["loud"], np.float32),
        events=np.array(out["events"]), distress=np.array(out["distress"]), app_any=np.array(out["app_any"]),
        group=np.array([by_id[i]["group"] for i in ids]), split=np.array([by_id[i]["split"] for i in ids]),
        uploader=np.array([by_id[i]["username"] for i in ids]), name=np.array([by_id[i]["name"] for i in ids]),
        env=np.array([str(by_id[i].get("env")) for i in ids]),
        y=np.array([int(by_id[i]["group"] in DANGER_GROUPS) for i in ids]))
    print(f"done: {len(ids)} clips, {len(errors)} errors, {time.time() - t0:.0f}s")
    for e in errors[:10]:
        print("  error", e)


if __name__ == "__main__":
    main()
