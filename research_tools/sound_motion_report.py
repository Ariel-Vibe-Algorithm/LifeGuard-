# -*- coding: utf-8 -*-
"""
sound_motion_report.py - the sound + motion field test (m3/sound_motion_field_test/), from the phone's exported logs.

Input: fieldtest_<participant>_<kind>_<t0>.jsonl files exported from the Android app (FieldTest.kt): one line per
analysed 1.5 s window (CLAP score + level), motion signal, question the fusion asked, and "event now" mark. No audio.

Every rule is replayed on the same sessions, so they are compared on identical data:
  sound_high   - the danger-sound popup alone (a window at "high")
  sound_check  - sound alone at the sensitive level (a window at "check" or "high")
  motion_only  - the existing motion fusion: 2 different motion signals within 90 s
  sound_motion - the new rule: a sound signal (window at check/high, at most one per 10 s) + a motion signal,
                 or 2 motion signals, within 90 s (MotionFusion with "danger_sound" added; HazardRuntime.onSoundDanger)
Staged sessions: each mark is one event; a rule catches it if it fires from 30 s before to 60 s after the mark.
Daily sessions: alerts per hour (alerts closer than 120 s count once).
The criteria are fixed in m3/sound_motion_field_test/PREREG.json before any session is recorded; this script reads
them and prints the decision. Usage:

    python research_tools/sound_motion_report.py research_data/field_sm/*.jsonl [--json out.json]
"""
import argparse
import glob
import json
import math
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREREG = os.path.join(ROOT, "m3", "sound_motion_field_test", "PREREG.json")
FUSION_WINDOW_S = 90.0          # MotionFusion.Config.windowMs
SOUND_GAP_S = 10.0              # HazardRuntime.SOUND_SIGNAL_GAP_MS
BEFORE_S, AFTER_S = 30.0, 60.0  # an alert from 30 s before to 60 s after the mark catches the staged event
MERGE_S = 120.0                 # daily: alerts closer than this are one alert
RULES = ("sound_high", "sound_check", "motion_only", "sound_motion")


def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load(path):
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    if not rows or rows[0].get("type") != "start":
        raise ValueError(f"{path}: not a field-test log")
    start = rows[0]
    end_t = max([r.get("t", 0.0) for r in rows if "t" in r] + [0.0])
    return {"path": os.path.basename(path), "kind": start["kind"], "participant": start["participant"],
            "phone": start.get("phone"), "hours": end_t / 3600.0, "rows": rows}


def fusion(signals):
    """MotionFusion.add: a question when >= 2 different kinds are within 90 s; the set is cleared after a question."""
    out, held = [], []
    for t, kind in sorted(signals):
        held = [(u, k) for u, k in held if t - u <= FUSION_WINDOW_S] + [(t, kind)]
        if len({k for _, k in held}) >= 2:
            out.append(t)
            held = []
    return out


def alerts(sess):
    rows = sess["rows"]
    win = [(r["t"], r.get("lv")) for r in rows if r["type"] == "w" and "lv" in r]
    motion = [(r["t"], r["src"]) for r in rows if r["type"] == "m" and r["src"] != "danger_sound"]
    sound_sig, last = [], -1e9
    for t, lv in win:
        if lv in ("check", "high") and t - last >= SOUND_GAP_S:
            sound_sig.append((t, "danger_sound"))
            last = t
    return {"sound_high": [t for t, lv in win if lv == "high"],
            "sound_check": [t for t, lv in win if lv in ("check", "high")],
            "motion_only": fusion(motion),
            "sound_motion": fusion(motion + sound_sig),
            "asked_on_phone": [r["t"] for r in rows if r["type"] == "q"]}


def merged(ts):
    out = []
    for t in sorted(ts):
        if not out or t - out[-1] > MERGE_S:
            out.append(t)
    return out


def report(paths):
    sessions = [load(p) for p in paths]
    staged = [s for s in sessions if s["kind"] == "staged"]
    daily = [s for s in sessions if s["kind"] == "daily"]
    res = {"sessions": len(sessions), "staged": {}, "daily": {}}
    caught = defaultdict(int)
    n_events = 0
    for s in staged:
        al = alerts(s)
        for m in (r["t"] for r in s["rows"] if r["type"] == "mark"):
            n_events += 1
            for rule in RULES + ("asked_on_phone",):
                caught[rule] += any(m - BEFORE_S <= t <= m + AFTER_S for t in al[rule])
    res["staged"] = {"events": n_events, "participants": len({s["participant"] for s in staged}),
                     "phones": len({s["phone"] for s in staged}),
                     "recall": {r: {"caught": caught[r], "rate": caught[r] / n_events if n_events else None,
                                    "ci95": wilson(caught[r], n_events)} for r in RULES + ("asked_on_phone",)}}
    hours = sum(s["hours"] for s in daily)
    per_h = defaultdict(int)
    for s in daily:
        al = alerts(s)
        for rule in RULES + ("asked_on_phone",):
            per_h[rule] += len(merged(al[rule]))
    res["daily"] = {"hours": hours, "participants": len({s["participant"] for s in daily}),
                    "alerts": dict(per_h), "per_hour": {r: (per_h[r] / hours if hours else None) for r in per_h}}
    return res


def decide(res, pre):
    c = pre["criteria"]
    st, dl = res["staged"], res["daily"]
    enough = (st["events"] >= c["min_staged_events"] and st["participants"] >= c["min_participants"]
              and st["phones"] >= c["min_phone_models"] and dl["hours"] >= c["min_daily_hours"]
              and dl["participants"] >= c["min_participants"])
    rec = st["recall"]["sound_motion"]["rate"] or 0.0
    fa = dl["per_hour"].get("sound_motion")
    gain = rec - (st["recall"]["sound_high"]["rate"] or 0.0)
    out = {"enough_data": enough,
           "primary_recall": {"value": rec, "target": c["sound_motion_recall_min"], "pass": rec >= c["sound_motion_recall_min"]},
           "primary_false_alarms": {"value": fa, "target": c["sound_motion_prompts_per_hour_max"],
                                    "pass": fa is not None and fa <= c["sound_motion_prompts_per_hour_max"]},
           "secondary_gain_over_sound_high": {"value": gain, "target": c["gain_over_sound_high_min"],
                                              "pass": gain >= c["gain_over_sound_high_min"]}}
    out["decision"] = ("not enough data yet - keep recording" if not enough else
                       pre["decision_rule"]["pass"] if out["primary_recall"]["pass"] and out["primary_false_alarms"]["pass"]
                       else pre["decision_rule"]["fail"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    paths = sorted({p for g in a.logs for p in glob.glob(g)})
    res = report(paths)
    pre = json.load(open(PREREG, encoding="utf-8"))
    res["decision"] = decide(res, pre)
    st, dl = res["staged"], res["daily"]
    print(f"staged: {st['events']} events, {st['participants']} participants, {st['phones']} phone models")
    for r, v in st["recall"].items():
        lo, hi = v["ci95"]
        print(f"  {r:14s} caught {v['caught']}/{st['events']}" + (f" = {v['rate']:.0%} (95% CI {lo:.0%}-{hi:.0%})" if lo is not None else ""))
    print(f"daily: {dl['hours']:.1f} h, {dl['participants']} participants")
    for r, v in dl["per_hour"].items():
        print(f"  {r:14s} {dl['alerts'][r]} alerts = {v:.3f}/h" if v is not None else f"  {r}: -")
    print("decision:", res["decision"]["decision"])
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
