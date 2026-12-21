// JS == Python parity for the PWA's CLAP sound-danger model (server/web/clap_engine.js + the vendored onnxruntime-web).
// Vectors: fixtures/clap_parity.json (tools/build_clap_phone.py - sound_danger.py itself: windows, clap_features,
// the onnxruntime encoder, window scores, assess() for area ratios None / 1.7 / 2.5, and a score sweep).
// Optional: --monitor <file.json> = hazard_monitor.process scenarios for the danger_sound popup rule, written by
// tests/test_pwa_clap_parity.py from the real Python HazardMonitor; compared with hazard_core.MonitorCore.
// Usage: node run_clap_parity.mjs [--monitor f]  -> prints "CLAP_PARITY_SUMMARY {json}" last; exit 0 = all equal.
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const WEB = path.join(ROOT, 'server', 'web');
const VENDOR = path.join(WEB, 'vendor', 'onnxruntime-web');
const MODELS = path.join(ROOT, 'models');
const K = await import(pathToFileURL(path.join(WEB, 'clap_engine.js')).href);
const C = await import(pathToFileURL(path.join(WEB, 'hazard_core.js')).href);
const fx = JSON.parse(fs.readFileSync(path.join(HERE, 'fixtures', 'clap_parity.json'), 'utf8'));
const monArg = process.argv.indexOf('--monitor');
const monFx = monArg > 0 ? JSON.parse(fs.readFileSync(process.argv[monArg + 1], 'utf8')) : null;

const checks = [];
let failed = false;
async function check(name, fn) {
  try {
    const info = await fn();
    checks.push({ name, ok: true, ...(info ? { info } : {}) });
  } catch (e) {
    failed = true;
    checks.push({ name, ok: false, error: String((e && e.stack) || e) });
  }
}
const f32 = (b64) => { const b = Buffer.from(b64, 'base64'); return new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); };
const sha = (buf) => createHash('sha256').update(buf).digest('hex');
const ratioOf = (key) => (key === 'None' ? null : Number(key));
function maxDiff(a, b) {
  if (a.length !== b.length) throw new Error(`length ${a.length} != ${b.length}`);
  let d = 0;
  for (let i = 0; i < a.length; i++) d = Math.max(d, Math.abs(a[i] - b[i]));
  return d;
}
const e2 = (v) => Number(v.toExponential(2));

const headJson = JSON.parse(fs.readFileSync(path.join(MODELS, 'clap_head.json'), 'utf8'));
const headBin = fs.readFileSync(path.join(MODELS, 'clap_head.bin'));
const head = K.loadHead(headJson, headBin);

await check('files: clap_head.bin / clap_audio.onnx / vendored onnxruntime-web match their sha256', () => {
  if (sha(headBin) !== headJson.bin_sha256) throw new Error('clap_head.bin sha256');
  if (sha(fs.readFileSync(path.join(MODELS, headJson.onnx))) !== headJson.onnx_sha256) throw new Error('clap_audio.onnx sha256');
  const out = {};
  for (const f of K.ORT_FILES) {
    const b = fs.readFileSync(path.join(VENDOR, f.name));
    if (b.length !== f.bytes || sha(b) !== f.sha256) throw new Error(`${f.name}: ${b.length} bytes, sha ${sha(b)}`);
    out[f.name] = f.bytes;
  }
  return { ort_version: K.ORT_VERSION, ...out };
});

// (a) front end
await check('(a) front end: windows + log-mel features == sound_danger.clap_features', () => {
  const out = {};
  let worst = 0;
  for (const [name, c] of Object.entries(fx.clips)) {
    const x = f32(c.x16);
    const ws = K.windows(x, head.fe.window);
    const sizes = ws.map((w) => w.length);
    if (JSON.stringify(sizes) !== JSON.stringify(c.window_sizes)) throw new Error(`${name}: windows ${sizes} != ${c.window_sizes}`);
    const t0 = performance.now();
    const diffs = ws.map((w, i) => maxDiff(K.clapFeatures(head, w), f32(c.features[i])));
    const d = Math.max(...diffs);
    worst = Math.max(worst, d);
    out[name] = { windows: sizes, max_abs_db: e2(d), ms_per_window: Math.round((performance.now() - t0) / ws.length) };
  }
  if (!(worst < 1e-3)) throw new Error(`max abs diff ${worst} dB >= 1e-3: ${JSON.stringify(out)}`);
  return { max_abs_db: e2(worst), ...out };
});

// (b) SVM head + Platt
await check('(b) SVM head on the fixture embeddings == window scores', () => {
  let worst = 0;
  const out = {};
  for (const [name, c] of Object.entries(fx.clips)) {
    const js = c.embeddings.map((e) => K.svmScore(head, f32(e)));
    const d = maxDiff(js, c.scores);
    worst = Math.max(worst, d);
    out[name] = { py: c.scores.map((s) => Number(s.toFixed(5))), js: js.map((s) => Number(s.toFixed(5))) };
  }
  if (!(worst < 1e-4)) throw new Error(`max score diff ${worst}`);
  return { max_abs_score: e2(worst), ...out };
});

// (c) + (d) need onnxruntime-web
let model = null;
const loadMs = { ms: 0 };
await check('onnxruntime-web (vendored, WASM CPU, 1 thread) loads the CLAP encoder', async () => {
  const ort = await import(pathToFileURL(path.join(VENDOR, 'ort.wasm.bundle.min.mjs')).href);
  const t0 = performance.now();
  model = await K.ClapModel.create({
    ort, head: headJson, bin: headBin, onnx: fs.readFileSync(path.join(MODELS, headJson.onnx)),
    wasmBinary: fs.readFileSync(path.join(VENDOR, 'ort-wasm-simd-threaded.wasm')),
  });
  loadMs.ms = Math.round(performance.now() - t0);
  return { load_ms: loadMs.ms, inputs: model.session.inputNames, output: model.output, threads: ort.env.wasm.numThreads };
});

await check('(c) ORT-web encoder on the fixture features == onnxruntime (Python) embeddings; 0 decision flips', async () => {
  if (!model) throw new Error('no model');
  let worstE = 0, worstS = 0, flips = 0, n = 0;
  const ms = [];
  const out = {};
  for (const [name, c] of Object.entries(fx.clips)) {
    const scores = [];
    for (let i = 0; i < c.features.length; i++) {
      const t0 = performance.now();
      const emb = await model.embed(f32(c.features[i]));
      ms.push(performance.now() - t0);
      worstE = Math.max(worstE, maxDiff(emb, f32(c.embeddings[i])));
      scores.push(K.svmScore(head, emb));
    }
    worstS = Math.max(worstS, maxDiff(scores, c.scores));
    for (const key of Object.keys(c.assess)) {
      n++;
      const js = K.assessScores(head, scores, ratioOf(key));
      if (js.level !== c.assess[key].level) flips++;
    }
    out[name] = scores.map((s) => Number(s.toFixed(5)));
  }
  if (flips) throw new Error(`${flips} decision flips`);
  if (!(worstE < 1e-2)) throw new Error(`embedding max diff ${worstE}`);
  return { max_abs_embedding: e2(worstE), max_abs_score: e2(worstS), flips, decisions: n,
    encoder_ms: { first: Math.round(ms[0]), median: Math.round(ms.slice().sort((a, b) => a - b)[ms.length >> 1]) }, scores: out };
});

await check('(d) full assess() on each clip == sound_danger.assess (None / 1.7 / 2.5)', async () => {
  if (!model) throw new Error('no model');
  let worstP = 0;
  const out = {};
  for (const [name, c] of Object.entries(fx.clips)) {
    const x = f32(c.x16);
    const t0 = performance.now();
    for (const [key, py] of Object.entries(c.assess)) {
      const js = await model.assess(x, ratioOf(key));
      for (const k of Object.keys(py)) if (!(k in js)) throw new Error(`${name}/${key}: missing ${k}`);
      for (const k of ['model', 'level', 'detected', 'points', 'area_tier', 'area_ratio', 'base_threshold']) {
        if (js[k] !== py[k]) throw new Error(`${name}/${key}.${k}: py ${py[k]} js ${js[k]}`);
      }
      for (const k of ['threshold', 'high_threshold']) if (Math.abs(js[k] - py[k]) > 1e-9) throw new Error(`${name}/${key}.${k}: py ${py[k]} js ${js[k]}`);
      const dp = Math.abs(js.probability - py.probability);
      worstP = Math.max(worstP, dp);
      if (dp > 1e-3) throw new Error(`${name}/${key}.probability: py ${py.probability} js ${js.probability}`);
      if (Math.abs(js.score - py.score) > 5e-3) throw new Error(`${name}/${key}.score: py ${py.score} js ${js.score}`);
      if (!Array.isArray(js.reasons)) throw new Error('reasons');
      out[`${name}/${key}`] = `${js.level} p=${js.probability} (py ${py.probability})`;
    }
    out[`${name}/ms_per_assess`] = Math.round((performance.now() - t0) / Object.keys(c.assess).length);
  }
  return { max_abs_probability: e2(worstP), ...out };
});

// (e) sweep through probability / threshold / tier / level
await check('(e) score sweep: probability, thresholds (1e-9), tier, level for ratios None / 1.2 / 1.7 / 2.5 / 9.0', () => {
  let worstT = 0, worstP = 0, rows = 0;
  for (const row of fx.sweep) {
    const p = K.probability(head, row.score);
    worstP = Math.max(worstP, Math.abs(p - row.probability));
    for (const [key, py] of Object.entries(row)) {
      if (key === 'score' || key === 'probability') continue;
      const r = ratioOf(key);
      const t = K.threshold(headJson.base_threshold, r, head.cap), th = K.threshold(headJson.high_threshold, r, head.cap);
      worstT = Math.max(worstT, Math.abs(t - py.threshold), Math.abs(th - py.high_threshold));
      const tier = K.areaTier(r, head.limits);
      const level = p >= th ? 'high' : p >= t ? 'check' : 'none';
      // the level as assessScores computes it, too
      const a = K.assessScores(head, [row.score], r);
      if (tier !== py.tier || level !== py.level || a.level !== py.level || a.area_tier !== py.tier) {
        throw new Error(`score ${row.score} ratio ${key}: js ${tier}/${level}/${a.level} py ${py.tier}/${py.level}`);
      }
      rows++;
    }
  }
  if (!(worstT < 1e-9) || !(worstP < 1e-9)) throw new Error(`threshold diff ${worstT}, probability diff ${worstP}`);
  // unknown / bad data is never "safe": NaN / Infinity / below the median = the base threshold
  for (const r of [NaN, Infinity, -Infinity, 0.3, undefined]) {
    if (K.threshold(headJson.base_threshold, r) !== K.threshold(headJson.base_threshold, null)) throw new Error(`ratio ${r} changed the threshold`);
  }
  return { rows, max_abs_threshold: e2(worstT), max_abs_probability: e2(worstP) };
});

// hazard_core.MonitorCore: the danger_sound popup rule == hazard_monitor.HazardMonitor (scenarios from Python)
const canon = (v) => (Array.isArray(v) ? v.map(canon) : v && typeof v === 'object'
  ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, canon(v[k])])) : v);
const same = (a, b) => JSON.stringify(canon(a)) === JSON.stringify(canon(b));
if (monFx) {
  await check('MonitorCore danger_sound rule == hazard_monitor.process (listen / walk_only / walking / high only / distress first)', () => {
    const out = {};
    for (const sc of monFx.scenarios) {
      const now = 1000;
      const walkingFn = sc.walking == null ? undefined : sc.walking === 'error' ? () => { throw new Error('x'); } : () => !!sc.walking;
      const mon = new C.MonitorCore({ prefsFn: () => ({ ...sc.prefs }), clock: () => now, walkingFn });
      // the same view as the Python side: everything for danger_sound, kind/category for the rest
      const res = mon.process(sc.reports, now).map(({ kind, alert, show, why }) => (alert.category === 'danger_sound'
        ? { kind, category: alert.category, show, why, family: alert.family, severity: alert.severity, confidence: alert.confidence,
          label_he: alert.label_he, explanation: alert.explanation, meta: alert.meta }
        : { kind, category: alert.category }));
      if (!same(res, sc.result)) throw new Error(`${sc.name}:\n py ${JSON.stringify(canon(sc.result))}\n js ${JSON.stringify(canon(res))}`);
      out[sc.name] = res.map((r) => `${r.kind}:${r.category}`).join(',') || '-';
    }
    return out;
  });

  await check('assess() with reasons (Hebrew) == sound_danger.assess on fixed window scores, 8 area ratios incl. NaN', () => {
    let n = 0;
    for (const c of monFx.assess) {
      const ratio = c.ratio === 'nan' ? NaN : c.ratio;
      const js = K.assessScores(head, c.scores, ratio);
      if (!same(js, c.py)) throw new Error(`scores ${c.scores} ratio ${c.ratio}:\n py ${JSON.stringify(canon(c.py))}\n js ${JSON.stringify(canon(js))}`);
      n++;
    }
    return { cases: n };
  });
}

if (model) await model.release();
const summary = { ok: !failed, checks };
for (const c of checks) console.log(c.ok ? 'PASS' : 'FAIL', c.name, c.ok ? JSON.stringify(c.info || '') : c.error);
console.log('CLAP_PARITY_SUMMARY ' + JSON.stringify(summary));
process.exit(failed ? 1 : 0);
