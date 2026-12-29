// hazard_worker.js - module Web Worker: runs YAMNet + the hazard heads on 1.5 s windows off the main thread, and the
// CLAP sound-danger model (clap_engine.js + our vendored onnxruntime-web) on the same windows when the page asks.
// The page fetches the model files (Cache Storage) and transfers them here.
// In: {type:'init', yamnet: <manifest>, bin: ArrayBuffer, heads: <json>}
//     | {type:'clap_init', head: <clap_head.json>, bin, onnx, wasm: ArrayBuffer}
//     | {type:'window', id, audio: Float32Array, sr, clap: bool, area_ratio: number|null}
//     | {type:'yamnet', id, audio: Float32Array} (test hook: raw YAMNet output)
//     | {type:'clap', id, x16: Float32Array, area_ratio} (test hook: sound_danger.assess on 16 kHz audio)
// Out: {type:'ready'} | {type:'error', message} | {type:'report', id, report, ms} | {type:'yamnet', id, n, scores, emb}
//      | {type:'clap_ready', version, ms} | {type:'clap_error', message} | {type:'clap', id, result, ms}
// No audio leaves this worker; it keeps nothing between windows.
import { Yamnet, loadHeads, analyze, to16k } from './hazard_engine.js';
import { ClapModel, ORT_FILES, assessScores } from './clap_engine.js';

// same origin only: the ORT module and its .wasm are served by our own server (server/web/vendor/onnxruntime-web/)
const ORT_URL = new URL('./vendor/onnxruntime-web/' + ORT_FILES[0].name, import.meta.url).href;
const ORT_WASM_URL = new URL('./vendor/onnxruntime-web/' + ORT_FILES[1].name, import.meta.url).href;

let yam = null;
let heads = null;
let clap = null;
let clapLoading = null;

async function initClap(m) {
  if (clap) return clap;
  if (!clapLoading) {
    clapLoading = (async () => {
      const ort = await import(ORT_URL);
      // wasmPaths as an object: ORT keeps the loader bundled in that module (no extra script import) and, with
      // wasmBinary given, fetches nothing at all
      return ClapModel.create({ ort, head: m.head, bin: m.bin, onnx: new Uint8Array(m.onnx), wasmBinary: m.wasm, wasmPaths: { wasm: ORT_WASM_URL } });
    })();
    clapLoading.catch(() => { clapLoading = null; });
  }
  clap = await clapLoading;
  return clap;
}

self.onmessage = async (ev) => {
  const m = ev.data || {};
  try {
    if (m.type === 'init') {
      yam = new Yamnet(m.yamnet, new Float32Array(m.bin));
      heads = loadHeads(m.heads);
      self.postMessage({ type: 'ready', model_version: `${heads.v1.version}+${heads.v2 ? heads.v2.version : ''}` });
    } else if (m.type === 'clap_init') {
      const t0 = performance.now();
      try {
        const c = await initClap(m);
        self.postMessage({ type: 'clap_ready', version: c.version, ms: Math.round(performance.now() - t0) });
      } catch (e) {
        // no WebAssembly SIMD / out of memory / a broken file: the rest of the detector keeps working without it
        self.postMessage({ type: 'clap_error', message: String((e && e.message) || e) });
      }
    } else if (m.type === 'window') {
      if (!yam) throw new Error('model not loaded');
      const t0 = performance.now();
      const report = analyze(heads, m.audio, m.sr, (x16) => yam.analyze(x16));
      // audio_intel adds sound_danger to every report; the PWA only runs it when its popup can fire (the page asks)
      report.sound_danger = null;
      if (clap && m.clap && (report.quality || {}).status !== 'unavailable') {
        const t1 = performance.now();
        try {
          report.sound_danger = await clap.assess(to16k(m.audio, m.sr), m.area_ratio ?? null);
        } catch (e) {
          report.sound_danger_error = String((e && e.message) || e);   // optional model: the report is otherwise unchanged
        }
        report.clap_ms = Math.round(performance.now() - t1);
      }
      self.postMessage({ type: 'report', id: m.id, report, ms: Math.round(performance.now() - t0) });
    } else if (m.type === 'yamnet') {
      if (!yam) throw new Error('model not loaded');
      const r = yam.analyze(m.audio);
      self.postMessage({ type: 'yamnet', id: m.id, n: r.n, scores: r.scores, emb: r.emb }, [r.scores.buffer, r.emb.buffer]);
    } else if (m.type === 'clap') {
      if (!clap) throw new Error('CLAP model not loaded');
      const t0 = performance.now();
      const scores = await clap.windowScores(m.x16);
      const result = assessScores(clap.head, scores, m.area_ratio ?? null);
      self.postMessage({ type: 'clap', id: m.id, result, scores, ms: Math.round(performance.now() - t0) });
    }
  } catch (e) {
    self.postMessage({ type: m.type === 'init' ? 'error' : m.type === 'clap' ? 'clap' : 'report', id: m.id, error: String((e && e.message) || e), message: String((e && e.message) || e) });
  }
};
