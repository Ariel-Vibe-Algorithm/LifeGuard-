# CLAUDE.md

Guidance for Claude Code (and humans) working in this repository.

## What this is

LifeGuard is a personal-safety app (Windows desktop prototype in Python/Tkinter, a Python server, an Android app)
built in a vibe-coding course at Ariel University. The course deliverable on top of it is a **data project**:
crime by statistical area in 10 Israeli cities (2024–2025), cleaned, explored, and shown in a Streamlit dashboard.

**Milestone 2 (current submission):** what is graded is `main` of the team repo in the course org
(`github.com/Ariel-Vibe-Algorithm/LifeGuard-`), deadline 2026-11-25 14:00. The deliverable is the **Jupyter notebook**
(`notebook/eda_notebook.ipynb`) + clean data + Data Card + README (problem, y, source, fixes, team table, one insight,
baseline). The Streamlit dashboard is a bonus, not required for this milestone. Every graph in the notebook must be
followed by a written conclusion, and the notebook must run top to bottom (Run All) from a fresh clone.
Every team member needs at least one commit under their own GitHub account.

## Course deliverable – where things are

| Path | What |
|---|---|
| `research/datasets/crime_by_stat_area_summary.csv` | Raw data (1,126 rows, 19 cols). **Never edit by hand**; it is the cleaning input |
| `dashboard/clean.py` | Raw → `dashboard/data/cleaned.csv` (530 rows). Every step logged; asserts fail loudly |
| `dashboard/data/cleaned.csv` | Cleaned data the dashboard reads. Regenerate with `python dashboard/clean.py`, don't hand-edit |
| `dashboard/app.py` | Streamlit dashboard, two separate parts: (A) retrospective 2025 – what happened; (B) prediction of 2025 from 2024 features only. 8 metric cards, 4 Plotly charts, filters, baseline table, data table |
| `dashboard/DATA_CARD.md` | Source, row counts, every cleaning fix + reason, open issues |
| `dashboard/requirements.txt` | Dashboard deps only (streamlit, pandas, plotly) |
| `notebook/eda_plan.md`, `notebook/eda_notebook.ipynb` | EDA plan (7 sections) and the notebook that executes it, reading the raw CSV |
| `notebook/requirements.txt` | Notebook deps (pandas, numpy, matplotlib, jupyter) |
| `INSIGHTS.md` | The insight + baseline comparison, with numbers |
| `m3/compare_models.py` | M3: logistic regression, decision tree, random forest vs. the baseline and the 2.12 rule on one held-out test (70/30 by area, seed 42) + leave-one-city-out check. Writes `m3/results.json` and `docs/crime.html` |
| `m3/audio_extract.py`, `m3/audio_windows.py`, `m3/compare_audio_models.py` | M3 audio: YAMNet features + the app's current decision for the Freesound API collection (`research_data/`, not in git), per-1.5 s-window YAMNet features (as `hazard_monitor` listens), then LR / tree / forest vs. the app rule on the uploader-disjoint test. Chooses by 5-fold uploader-grouped CV on train+val, exports the chosen model to `models/sound_danger.npz`, writes `m3/audio_results.json` and `docs/sound.html` |
| `sound_danger.py`, `area_risk.py` | App: the sound-danger model (runs on the YAMNet pass `audio_intel` already does) with a threshold that drops as the area's crime ratio to the city median rises (`logit(t) = logit(t0) − log(clamp(ratio, 1, 3))`); unknown area = base threshold, never "safe". `area_risk.py` is Daniel's module (CBS 2022 statistical areas, max ratio of the last two years, `models/area_risk.json.gz` in git; also lowers the YAMNet category thresholds via `models/area_sensitivity.json`, settings switch "רגישות לפי אזור"); the sound model takes its ratio through `area_risk.sound_ratio(area)` / `ratio_at(location, username)`, so the same switch turns both off. A `danger_sound` alert carries `area_lowered` so `danger_level` doesn't raise it a second time. Features = YAMNet mean+max only (2048, no loudness). Risk assessment: "check" = 1 point, "high" = 3. The continuous-listener popup is opt-in (`hazard_alerts.DEFAULTS["danger_sound_listen"] = False`) and fires only at "high". Sound alone never starts SOS |
| `m3/improve_audio_model.py`, `m3/label_rules.py` | Improvement round (16.12): the shipped model is a 10-sound-type softmax (2 heads averaged, P(danger) = P(scream) + P(blow)), numpy-only, `kind="multiclass"`. Thresholds from out-of-fold CV: "check" = recall 85%, "high" = precision ≥ 95% and no more window false alarms/hour than the M3 LR (~19/h on hard negatives; ~955/h at "check", so "check" never drives the listener). Judged once on a fresh uploader-disjoint Freesound set (`research_data/fresh/`, not in git; spent after that run) with criteria fixed in the script before the run. `label_rules.py` = title-keyword label audit, used for evaluation only. `compare_audio_models.py` no longer overwrites the model once `m3/audio_improve.json` exists |
| `model/compare_models.py`, `model/build_page.py` | Daniel's M3 submission: three models vs. the baseline and the either-year rule (80/20 area split from `baseline.md` §6, chosen by F2 on training areas). `build_page.py` writes `docs/index.html`. The notebook's section 8 imports `compare_models.py` for the honest check (train vs test F2, leakage) |
| `docs/index.html`, `docs/sound.html`, `docs/crime.html` | The public M3 pages (GitHub Pages from `/docs`): `index.html` = the submission page (`model/build_page.py`): part A the sound model (central; `m3/audio_results.json` test table, 30-row sample, one missed row), part B the area model (Daniel's comparison + one wrong row), part C the area-sensitive listening; it links to `sound.html` = the sound model (`m3/compare_audio_models.py`); `crime.html` = our 70/30 area-model run (`m3/compare_models.py`), a second analysis with different numbers — the team should decide whether to keep it. Generated, don't hand-edit |

Commands (from the repo root):
```
pip install -r dashboard/requirements.txt
python dashboard/clean.py
streamlit run dashboard/app.py
```

## What we learned about the data (from the EDA)

Full list, one conclusion per graph: `notebook/conclusions.md`.

- **Only 47% of areas are usable** (530 of 1,126): 249 have no census population, 322 have 0 cases in both years
  despite thousands of residents (unassigned in police data = missing, not safe), 25 have < 1,000 residents.
- **The answer is imbalanced:** 78 of 530 (14.7%) are high-risk in 2025, so accuracy alone misleads; recall is the main metric.
- **The signal is persistence:** ratio-to-city-median 2024 vs 2025 correlates at r ≈ 0.97; `ratio_2024` vs `high_risk_2025` = 0.72.
  The rule `ratio_2024 ≥ 2` gets recall 91.0%, precision 86.6%, accuracy 96.6%.
- **Baseline for M3 to beat:** majority class ("always no") = accuracy 85.3%, recall 0%.
- **Raw counts are a trap:** cases 2024 vs 2025 correlate at 0.98 mostly because big areas have more cases.
- **Visitor areas** (CBD/market/industrial) are 34% high-risk vs 11% elsewhere; the per-resident rate is inflated there.
- **Concentration differs by city:** > 20% of areas high-risk in Ashdod and Tel Aviv, < 7% in Holon and Petah Tikva.
- **y is rule-based** (ratio_2025 ≥ 2), so any 2025-derived column leaks the formula.

## Audio engine research (Nov 2026, appendices A–B in the notebook)

- Reports: `research/hazard_v3_freesound.md` (Freesound retrain + strict gate), `research/hazard_eval_stream.md` (shared evaluator), `research/audio_70_debate.md` (3-agent plan), team guide `research/AUDIO_ENGINE_TEAM_GUIDE.md`.
- Only distress voice passed the gate (6.2% → 15.5%, 0 extra false windows); it is **not promoted** yet — `models/shout_sequence.json` is calibrated on v1 scales and must be recalibrated first. `models/` is unchanged.
- Passive audio alone cannot reach 70% at a phone false-alarm budget; the agreed metric is per-category Episode Detection Rate with ≤ 0.125 check-ins/hour on real field background. Next step: `research_tools/field_test.py` (no audio stored).
- The Freesound test split is spent (`research_data/freesound/test_log.jsonl`); collect a new uploader-disjoint test set before measuring again. The fresh set (`research_data/fresh/`, 1,240 clips, 547 new uploaders) was used once on 2026-12-16 and is spent too: the 10-type model caught 84.8% of danger clips at "check" on title-cleaned labels (95% CI 80.0–88.7%; 78.9% on original labels) — the preregistered 85% was missed narrowly, the other criteria passed (beats the M3 LR on precision at equal recall and AUC), so per the decision rule it ships with that number. Any further threshold change needs another new set. Never commit `FREESOUND_API_KEY` or `research_data/`.
- **Gunshot in the continuous listener is opt-in** (product-owner decision 2026-12-16, `hazard_alerts.DEFAULTS["gunshot_listen"] = False`): the v2 gunshot head was promoted on 2026-11-15 despite failing gate B ("other" environment 2.3 → 16.3 false alarms/hour, `research/hazard_v2_benchmark.md`). The model file is unchanged and still runs in the risk assessment after a trigger. Android (`HazardPrefs.gunshotListen`) and the PWA (`hazard_core.js` DEFAULTS) mirror it, with the same opt-in switch in settings; parity vectors regenerated, model weights unchanged. `sound_danger` / `danger_sound_listen` are desktop-only (the PWA keeps the key only to match `DEFAULTS`).
- **Improved sound model (CLAP + RBF-SVM, 21.12.2026):** one preregistered run on new recordings passed all three criteria: recall 95.4% (146/153), 18.7% false flags on normal sounds (the shipped 10-type model: 56.7% at the same target), AUC 0.971. Result, criteria and script in `m3/clap_final/` (data and weights stay in `research_data/`); shown in `docs/index.html` section א6. In the app (on-device, local ONNX, no audio to third parties): next bullets. Those test sets are spent.
- **CLAP sound-danger model in the app (21.12.2026):** `sound_danger.py` uses CLAP + RBF-SVM first (`kind="clap_svm"`: `models/clap_audio.onnx` = CLAP audio encoder, Apache-2.0, float16-stored weights, 59 MB, run by onnxruntime on one thread, ~0.2 s per 1.5 s window; `models/sound_danger_clap.npz` = SVM head + Platt + thresholds), and falls back to the YAMNet 10-type model when onnxruntime or the files are missing. Event score = max over 1.5 s windows. "check" = the preregistered threshold (OOF recall 95%; one-shot test 95.4% recall, 18.7% false flags, `m3/clap_final/`); "high" (drives the opt-in listener) = the M3 LR's false-alarm budget, 18.7 false windows/h: OOF recall 49% vs 30% for the YAMNet model at a similar false-flag rate (`m3/clap_export.json`). The area rule is unchanged (it shifts the Platt logit). Built by `m3/export_clap_model.py` + `m3/clap_onnx_fp16.py` from `research_data/` (not in git). App pipeline vs the embeddings the test scored: max score diff 0.001, 0 decisions changed on 40 test clips. Desktop only; Android/PWA still use their own models. int8 quantisation broke it (30% flips): don't use it.
- **Danger-sound popups only on the way (21.12.2026, product-owner request):** `hazard_alerts.DEFAULTS["danger_sound_walk_only"] = True`; when the opt-in `danger_sound_listen` is on, `hazard_monitor` pops up a `danger_sound` window only while "ליווי הביתה" (the safety timer) is active (`walking_fn=engine.is_safety_timer_active`; unknown state = no popup). Why (shown in settings, `settings_ui.WALK_ONLY_BENEFITS`): at "high" the CLAP model had 0 false windows in 4.7 h of street / bus / station background, vs ~19/h on laughter, sports and children. Other sound categories and the post-trigger risk assessment are unchanged. The PWA keeps the key only to match `DEFAULTS` (parity fixture updated by hand: regenerating it with `tools/build_hazard_web.py` exposes older JS drift in `candidates` / `area_lowered`).
- **False-alarm memory (21.12.2026):** `false_alarm_memory.py`. On "התראת שווא" for a `danger_sound` popup, `engine.hazard_respond` → `hazard_monitor.forget_alert` stores the fingerprints of the windows that fired (`sound_danger.window_details`: the SVM input space, unit length, float16; not audio), encrypted in `user_settings`, ≤100 items, 180 days, per model version. Later `high` windows with cosine ≥ 0.8 and SVM score < 1.3 don't pop up. Pref `danger_sound_memory` (default on), count + "forget all" in settings. Listener popup only; the YAMNet fallback has no memory; the risk assessment never uses it. `assess()` adds `score` + `fingerprint` for CLAP, which `audio_intel.compact` doesn't store. Simulation: `m3/false_alarm_memory_sim.py`, `m3/false_alarm_memory.md`.
- **Danger meter on the home screen (22.12.2026, product-owner request):** `danger_meter.py` + `danger_meter_ui.py`: a small indicator on the home screen, inside the "מצב הבטיחות שלך" card ("נראה בטוח" = low, "לא בטוח" = medium/high), on by default, switched off in its window (`user_settings` key `danger_meter`). A click shows why and lets the user rate the place ("בטוח כאן" / "לא בטוח כאן"): the rating overrides the place part for 1 h within 200 m, in memory only; "safe" also clears earlier sounds, never a new one. Points (policy, not learned): area 1/2 (`area_risk`), night / dark street 1 each (`context_risk`), minus 1/2 for a police / fire station / ER hospital within 400/150 m (bundled list, offline; lowers the place part only, never a sound), plus the strongest danger sound of the last 10 min (`hazard_monitor.recent_sounds`: kind and time only, in memory). 2 = medium, 3 = high; no precise location or no crime data = the sound alone decides (product-owner decision: always an indicator, never "unknown"): the text is then "לא נשמעה סכנה", not "נראה בטוח", one danger sound is enough for "לא בטוח", and with the listener off it says "ההאזנה כבויה". **Loudness is never an input.** A voice-like sound counts 1, and 2 only when repeated within a minute. Display only: no alerts, no SOS, detection thresholds unchanged. Check on local clips (some may have been in training, so not a benchmark): detections on 0 of 48 Hebrew speech clips at 4 volumes, 0 of 96 acted loud angry / happy clips (CREMA-D, English), 2 of 40 laughter clips (ESC-50), 24 of 36 screams (Nonspeech7k). Nonstop laughter can still reach medium. Desktop only.
- **Sound models load when the app opens (22.12.2026):** `main.py` runs `audio_intel.preload()` in a background thread from the login window, because the first analysis took 2-5 s and the risk assessment waits `RISK_ASSESS_MAX_WAIT_SECONDS` (4 s). Every lazy loader (`audio_intel`, `sound_danger`, `acoustic_ai_module`) is wrapped in `load_once.locked`: before it, a caller during loading saw "loaded" with no model and skipped the sound analysis. `Yamnet._run` holds a lock, since the listener and the risk assessment share one TFLite interpreter (180 of 240 parallel calls failed without it). New lazy loaders need the same wrapper.
- **Smooth scrolling (23.12.2026, product-owner request):** every scroll area in the desktop app is `ui_theme.scrollable()` → `ScrollView`: the content is one frame moved with `place`, not a `Canvas` window (a Canvas repaints its whole surface on each step). A wheel notch glides 110 logical px (time-based ease-out, off with reduced motion); touchpad steps < 120 apply directly. One `bind_all` wheel listener finds the area under the pointer, so never call `unbind_all("<MouseWheel>")`. Every step is painted before the next one (`_paint_now` = `RedrawWindow(RDW_UPDATENOW)`, then `after_idle`), also for the touchpad and the bar: moving again before the paint smears old content over the screen, worst on a busy computer.
- Branch `wip-audio-checkin` (personal repo): unreviewed wiring of audio hits to the "הכל בסדר?" check-in — review + tests before merging.

## Analysis conventions (do not break these)

- **Answer column:** `high_risk_2025` = 1 if the 2025 rate per 1,000 residents is ≥ 2× the median of the same city in 2025.
- **Features come from 2024 only.** Any column computed from both years (`cases_total`, `rate_per_1000`,
  `ratio_city_median`, all `category_*`, flags `high_ratio_check_land_use` / `low_case_count`) is **leakage** and must not be used.
- **Zero cases in a populated area = missing, not safe.** Never present a dropped area as "safe".
- Work with **rate per resident / ratio to city median**, not raw counts (counts track area size, r ≈ 0.98 between years).
- The persistence-rule threshold (2.0) is fixed by the definition, not tuned on the test year.
- City medians are per city **and per year**, computed on the retained 530-row cohort (not on the 1,126 raw rows).
- Row `3000:2311+2312+2312` is **kept and marked** (`dup_stat_area_flag = 1`), not corrected: its population may be double-counted and cannot be verified. Don't describe it as fixed.
- Paths in `clean.py` / `app.py` are resolved from `Path(__file__)`, never the working directory. No hardcoded numbers in the dashboard.
- Numbers quoted in `INSIGHTS.md` / `DATA_CARD.md` must match `python dashboard/clean.py` output and the dashboard.
- User-facing text (dashboard, docs, notebook) is in **Hebrew**; code, identifiers and comments in English.

## The rest of the repo (existing LifeGuard app – leave unchanged unless asked)

- Root `*.py`: desktop app (`main.py` entry point, `engine.py` state machine, `ui_theme.py`, `*_ui.py` screens, `*_module.py` services).
- `server/`: backend (alerts, community, safety intel); `deploy/`: Docker/Caddy (`.env.example` only — **never commit `deploy/.env` or `deploy/secrets/`**).
- `android/`: Android + Wear OS app (Gradle). `tests/`: pytest + web e2e.
- `research/`, `research_tools/`: research reports and the scripts that built the data (`research_tools/israel_layer.py` built the raw CSV).
- `first_aid/`, `safe_places/`, `content/`, `models/`, `design/`, `tools/`: app content, models and build helpers.
- Root `requirements.txt` is for the desktop app — **don't add dashboard deps there**.

## Repo hygiene

- `.gitignore` ignores every `data/` folder (user data); `dashboard/data/` is explicitly re-included. Keep it that way.
- No secrets, local databases (`*.db`), `__pycache__`, build output or `node_modules` in commits.
