# -*- coding: utf-8 -*-
"""
מודל הסכנה הקולי (CLAP) ב-PWA (server/web/clap_engine.js + onnxruntime-web שמוגש מהשרת שלנו) == sound_danger.py.

1. הקבצים: clap_head.bin / clap_audio.onnx תואמים ל-sha256 שב-clap_head.json; onnxruntime-web שב-server/web/vendor
   הוא רק שני הקבצים שנבדקו (גרסה, גודל ו-sha256 כמו ב-NOTICE וב-clap_engine.ORT_FILES) + רישיון; אף קוד לא נטען מאתר אחר.
2. Node מריץ את קוד ה-JS על fixtures/clap_parity.json (tools/build_clap_phone.py): (a) front end מול clap_features,
   (b) ראש ה-SVM מול ציוני החלונות, (c) המקודד ב-onnxruntime-web מול onnxruntime של Python (0 החלטות שהתהפכו),
   (d) assess() מלא, (e) סריקת ציונים: הסתברות / סף לפי אזור / רמה.
3. כלל החלון של danger_sound ב-hazard_core.MonitorCore == hazard_monitor.HazardMonitor (תרחישים שנוצרים כאן מהקוד של
   Python): רק "high", רק כשהמתג דלוק, ועם "רק בזמן ליווי הביתה" רק בדרך; ו-assess() כולל הנימוקים (reasons).
דילוג (skip) אם אין node או שקבצי onnxruntime-web לא נמצאים.
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess

import numpy as np
import pytest

import hazard_alerts as HA
import hazard_monitor as HM
import sound_danger as SD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "server", "web")
VENDOR = os.path.join(WEB, "vendor", "onnxruntime-web")
MODELS = os.path.join(ROOT, "models")
E2E_DIR = os.path.join(ROOT, "tests", "web_e2e")
ORT_NAMES = ("ort.wasm.bundle.min.mjs", "ort-wasm-simd-threaded.wasm")


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _head():
    with open(os.path.join(MODELS, "clap_head.json"), encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- 1. files
def test_served_clap_files_match_the_head_and_the_desktop_model():
    head = _head()
    assert _sha(os.path.join(MODELS, "clap_head.bin")) == head["bin_sha256"]
    assert _sha(SD.CLAP_ONNX_PATH) == head["onnx_sha256"]
    d = np.load(SD.CLAP_HEAD_PATH, allow_pickle=False)
    info = json.loads(str(d["info"][0]))
    assert head["version"] == info["version"] and head["platt"] == info["platt"]
    assert (head["base_threshold"], head["high_threshold"]) == (info["base_threshold"], info["high_threshold"])
    assert head["ratio_cap"] == SD.RATIO_CAP and [tuple(t) for t in head["tier_limits"]] == list(SD.TIER_LIMITS)


def test_vendored_onnxruntime_web_is_exactly_the_checked_files():
    if not os.path.isdir(VENDOR):
        pytest.skip("server/web/vendor/onnxruntime-web חסר")
    assert sorted(os.listdir(VENDOR)) == sorted(ORT_NAMES + ("LICENSE", "NOTICE.md"))
    with open(os.path.join(VENDOR, "NOTICE.md"), encoding="utf-8") as fh:
        notice = fh.read()
    with open(os.path.join(WEB, "clap_engine.js"), encoding="utf-8") as fh:
        js = fh.read()
    with open(os.path.join(VENDOR, "LICENSE"), encoding="utf-8") as fh:
        assert "MIT License" in fh.read()
    version = re.search(r"ORT_VERSION = '([\d.]+)'", js).group(1)
    assert f"onnxruntime-web@{version}" in notice
    for name in ORT_NAMES:
        p = os.path.join(VENDOR, name)
        sha, size = _sha(p), os.path.getsize(p)
        assert sha in notice and f"{size:,}" in notice, name
        m = re.search(r"name: '" + re.escape(name) + r"', bytes: (\d+),[^}]*sha256: '([0-9a-f]{64})'", js, re.S)
        assert m and int(m.group(1)) == size and m.group(2) == sha, name
    # nothing from a CDN / other host: the bundle's only URL is a docs link in an error message
    with open(os.path.join(VENDOR, ORT_NAMES[0]), encoding="utf-8") as fh:
        urls = set(re.findall(r"https?://[\w./-]+", fh.read()))
    assert urls <= {"https://web.dev/cross-origin-isolation-guide/"}, urls
    for f in ("clap_engine.js", "hazard_worker.js", "hazard.js", "sw.js"):
        with open(os.path.join(WEB, f), encoding="utf-8") as fh:
            src = fh.read()
        assert not re.search(r"https?://(?!www\.w3\.org)", src.replace("https://*.tile.openstreetmap.org", "")), f


# ---------------------------------------------------------------- 3. scenarios from the real Python code
SD_HIGH = {"detected": True, "level": "high", "probability": 0.81, "threshold": 0.0547, "base_threshold": 0.054675,
           "high_threshold": 0.6468, "area_ratio": None, "area_tier": "unknown", "model": "clap_svm_2026-12-21",
           "points": 3, "score": 1.21}


def _report(events=(), distress=None, sd=None):
    return {"model_version": "hazard_audio_v1+hazard_audio_v2.1", "quality": {"status": "ok"}, "distress": distress,
            "sound_danger": sd,
            "events": [{"category": c, "severity_prior": s, "detection_confidence": 0.8, "label_he": c, "score": 5.0,
                        "threshold": 4.0, "model": "head", "near_threshold": False, "margin": 1.0} for c, s in events]}


def _view(out):
    """(kind, alert, show, why) -> what the JS check compares: everything for danger_sound; the kind/category of the
    rest (their meta differs on purpose: the PWA has no area data, see CLAUDE.md)."""
    rows = []
    for kind, a, show, why in out:
        r = {"kind": kind, "category": a["category"]}
        if a["category"] == "danger_sound":
            r.update(show=show, why=why, family=a["family"], severity=a["severity"], confidence=a["confidence"],
                     label_he=a["label_he"], explanation=a["explanation"], meta=a["meta"])
        rows.append(r)
    return rows


def _monitor_scenarios():
    on = dict(HA.DEFAULTS, danger_sound_listen=True)
    always = dict(on, danger_sound_walk_only=False)
    area = dict(SD_HIGH, probability=0.7, area_ratio=2.25, area_tier="high")       # 2.25: Python's .1f rounds to 2.2
    elev = dict(SD_HIGH, probability=0.66, area_ratio=1.7, area_tier="elevated")
    sc = [
        ("default_off", dict(HA.DEFAULTS), None, _report(sd=SD_HIGH)),
        ("listen_always", always, None, _report(sd=SD_HIGH)),
        ("walk_only_at_home", on, False, _report(sd=SD_HIGH)),
        ("walk_only_walking", on, True, _report(sd=SD_HIGH)),
        ("walk_only_unknown_state", on, "error", _report(sd=SD_HIGH)),
        ("walk_only_no_engine", on, None, _report(sd=SD_HIGH)),
        ("check_level_no_popup", always, None, _report(sd=dict(SD_HIGH, level="check", probability=0.3))),
        ("none_level_no_popup", always, None, _report(sd=dict(SD_HIGH, level="none", detected=False))),
        ("high_area_tie_2p25", always, None, _report(sd=area)),
        ("high_area_elevated", on, True, _report(sd=elev)),
        ("distress_first", always, None, _report(sd=SD_HIGH, distress={"detected": True, "probability": 0.7, "score": 2.0})),
        ("with_explosion", always, None, _report([("explosion", "high")], sd=SD_HIGH)),
        ("no_model", always, None, _report(sd=None)),
        ("popups_off_recorded", dict(always, popups=False), None, _report(sd=SD_HIGH)),
    ]
    out = []
    for i, (name, prefs, walking, rep) in enumerate(sc):
        if walking == "error":
            def wfn():
                raise RuntimeError("engine gone")
        else:
            wfn = None if walking is None else (lambda w=walking: w)
        mon = HM.HazardMonitor(f"clapjs{i}", can_show=lambda: (True, None), analyze=lambda x, sr, r=rep: r,
                               prefs_fn=lambda p=prefs: dict(p), walking_fn=wfn)
        res = mon.process((np.random.default_rng(i).standard_normal(24000) * 0.05).astype(np.float32))
        out.append({"name": name, "prefs": prefs, "walking": walking, "reports": [rep], "result": _view(res)})
    return out


def _assess_cases(monkeypatch):
    """sound_danger.assess (incl. its Hebrew reasons) on fixed window scores, without onnxruntime."""
    head = _head()
    monkeypatch.setitem(SD._STATE, "loaded", True)
    monkeypatch.setitem(SD._STATE, "model", {"platt": tuple(head["platt"])})
    monkeypatch.setitem(SD._STATE, "info", {"kind": "clap_svm", "version": head["version"],
                                             "base_threshold": head["base_threshold"],
                                             "high_threshold": head["high_threshold"], "platt": head["platt"]})
    cases = []
    for scores in ([-2.0], [0.0, 0.5], [1.5], [-0.55, -0.6, -0.5523], [0.9], [0.887]):
        monkeypatch.setattr(SD, "window_details", lambda x16, s=scores: (np.array(s, float), np.zeros((len(s), 768))))
        for ratio in (None, 0.4, 1.0, 1.7, 2.25, 2.5, 9.0, float("nan")):
            r = SD.assess(None, np.ones(16, np.float32), ratio)
            r.pop("fingerprint")
            cases.append({"scores": scores, "ratio": "nan" if isinstance(ratio, float) and math.isnan(ratio) else ratio,
                          "py": r})
    return cases


# ---------------------------------------------------------------- 2. + 3. node
def test_js_clap_equals_python(temp_env, monkeypatch, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node לא מותקן")
    if not all(os.path.isfile(os.path.join(VENDOR, n)) for n in ORT_NAMES):
        pytest.skip("onnxruntime-web לא נמצא ב-server/web/vendor/onnxruntime-web")
    fx = {"scenarios": _monitor_scenarios(), "assess": _assess_cases(monkeypatch)}
    # the scenarios themselves: what hazard_monitor does (so a wrong scenario can't make the JS check vacuous)
    got = {s["name"]: [r["category"] for r in s["result"]] for s in fx["scenarios"]}
    assert got["default_off"] == [] and got["listen_always"] == ["danger_sound"] and got["walk_only_at_home"] == []
    assert got["walk_only_walking"] == ["danger_sound"] and got["walk_only_unknown_state"] == []
    assert got["check_level_no_popup"] == [] and got["distress_first"] == ["distress_voice"]
    assert got["with_explosion"] == ["explosion"]          # the 20 s rate limit holds back the second, weaker popup
    assert "פי 2.2 " in next(s for s in fx["scenarios"] if s["name"] == "high_area_tie_2p25")["result"][0]["explanation"]
    path = tmp_path / "clap_monitor.json"
    path.write_text(json.dumps(fx, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run([node, "run_clap_parity.mjs", "--monitor", str(path)], cwd=E2E_DIR, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=900)
    out = proc.stdout or ""
    line = next((ln for ln in reversed(out.splitlines()) if ln.startswith("CLAP_PARITY_SUMMARY ")), None)
    assert line, f"no summary\nstdout:\n{out[-4000:]}\nstderr:\n{proc.stderr[-4000:]}"
    summary = json.loads(line[len("CLAP_PARITY_SUMMARY "):])
    report = "\n".join(f"{'PASS' if c['ok'] else 'FAIL'} {c['name']}: {c.get('error') or c.get('info') or ''}"
                       for c in summary["checks"])
    print(report)
    assert proc.returncode == 0 and summary["ok"], report
    names = " | ".join(c["name"] for c in summary["checks"])
    for part in ("(a) front end", "(b) SVM head", "(c) ORT-web encoder", "(d) full assess()", "(e) score sweep",
                 "MonitorCore danger_sound rule", "assess() with reasons"):
        assert part in names, part
    info = {c["name"][:3]: c.get("info") or {} for c in summary["checks"]}
    assert info["(a)"]["max_abs_db"] < 1e-3 and info["(c)"]["flips"] == 0
