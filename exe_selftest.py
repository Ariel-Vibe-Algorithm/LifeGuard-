# -*- coding: utf-8 -*-
"""
Build check for the packaged app: LifeGuard.exe --selftest report.json
Runs the sound models on a synthetic signal inside the EXE and writes what worked. No window, microphone, network or
user data. Exit code 0 = the sound engine and CLAP both ran. (It checks that they run, not how well they detect.)
"""
import json
import sys
import time


def run():
    import numpy as np
    import audio_intel
    import hazard_monitor
    import sound_danger
    sr = 16000
    t = np.arange(sr * 3) / sr
    x = (0.4 * np.sin(2 * np.pi * 900 * t) + 0.02 * np.random.default_rng(0).standard_normal(t.size)).astype("float32")
    out = {"frozen": bool(getattr(sys, "frozen", False)), "sound_danger": sound_danger.status()}
    t0 = time.perf_counter()
    out["preloaded"] = audio_intel.preload()                    # what main.py does when the app opens
    out["seconds_preload"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    report = audio_intel.analyze(x, sr) or {}
    out["seconds"] = round(time.perf_counter() - t0, 2)
    danger = report.get("sound_danger") or {}
    out["engine_ran"] = bool(report.get("category_scores"))
    out["clap_ran"] = str(danger.get("model", "")).startswith("clap") and "score" in danger
    out["score"] = danger.get("score")
    out["shout_rule"] = hazard_monitor.load_sequence_rule() is not None
    out["ok"] = bool(out["engine_ran"] and out["clap_ran"] and out["shout_rule"])
    return out


def main(argv=None):
    try:
        out = run()
    except Exception as exc:  # noqa: BLE001 - the report must be written even when a library is missing
        out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if argv:
        with open(argv[0], "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
    elif sys.stdout is not None:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out["ok"] else 1
