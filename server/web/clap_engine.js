// clap_engine.js - the CLAP sound-danger model ("is there a scream or a blow in this sound?") on the device, in plain JS
// + onnxruntime-web. A port of sound_danger.py (kind "clap_svm"): the same front end (16 -> 48 kHz, repeat-pad to 10 s,
// log-mel), the CLAP audio encoder (models/clap_audio.onnx, run by onnxruntime-web on the WebAssembly CPU backend, one
// thread), the RBF-SVM head, Platt calibration and the area rule for the thresholds. Inputs come from
// tools/build_clap_phone.py: models/clap_head.json (constants, FIR filter, byte layout) + models/clap_head.bin.
// Checked against Python by tests/web_e2e/run_clap_parity.mjs (fixtures/clap_parity.json).
//
// ES module without DOM: runs in the PWA's hazard worker and in node (the parity test). onnxruntime-web is passed in by
// the caller (the worker imports our vendored copy, server/web/vendor/onnxruntime-web/); nothing is loaded from any
// other host. Audio stays in memory and is dropped after the window: nothing is stored or sent.
// A detection is one piece of acoustic evidence - it never starts SOS on its own.

export const KIND = 'clap_svm';
// onnxruntime-web files vendored under server/web/vendor/onnxruntime-web/ (see NOTICE there). The page checks these
// hashes before it keeps a downloaded copy; the parity test checks them against the files.
export const ORT_VERSION = '1.31.1';
export const ORT_DIR = '/app/vendor/onnxruntime-web/';
export const ORT_FILES = [
  { name: 'ort.wasm.bundle.min.mjs', bytes: 77024, type: 'text/javascript; charset=utf-8',
    sha256: '51bd7168175767324ab0acfcfc4ca94a096a3826e3ebac9ccc4f195eb865f8dd' },
  { name: 'ort-wasm-simd-threaded.wasm', bytes: 14848852, type: 'application/wasm',
    sha256: '4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d' },
];
// sound_danger.TIER_HE / POINTS (POINTS also come from clap_head.json)
export const TIER_HE = {
  unknown: 'אין נתוני אזור', normal: 'אזור רגיל', elevated: 'אזור עם פשיעה גבוהה מהחציון',
  high: 'אזור עם פשיעה פי 2 ומעלה מהחציון העירוני',
};

// ------------------------------------------------------------------ area -> sensitivity (sound_danger.py, exactly)
export function logit(p) {
  p = Math.min(Math.max(Number(p), 1e-6), 1 - 1e-6);
  return Math.log(p / (1 - p));
}

export function sigmoid(z) {
  return z >= 0 ? 1 / (1 + Math.exp(-z)) : Math.exp(z) / (1 + Math.exp(z));
}

const known = (r) => r != null && Number.isFinite(Number(r));

/** sound_danger.area_tier: unknown (no data / NaN) / normal / elevated / high */
export function areaTier(ratio, limits = [[2.0, 'high'], [1.5, 'elevated']]) {
  if (!known(ratio)) return 'unknown';
  for (const [lim, name] of limits) if (Number(ratio) >= lim) return name;
  return 'normal';
}

/** sound_danger.area_shift: how far the decision logit drops in this area (0 = unknown or at/below the city median) */
export function areaShift(ratio, cap = 3.0) {
  if (!known(ratio)) return 0;
  return Math.log(Math.min(Math.max(Number(ratio), 1.0), cap));
}

/** sound_danger.threshold: logit(t) = logit(base) - log(clamp(ratio, 1, cap)). Unknown area = base, never "safe". */
export function threshold(base, ratio, cap = 3.0) {
  return sigmoid(logit(base) - areaShift(ratio, cap));
}

/** Python round(x, n) for report values (exact binary ties practically never happen). */
function pyRound(x, n) {
  return Number.isFinite(x) ? Number(x.toFixed(n)) : x;
}

/** Python f"{x:.{d}f}" (an exact binary tie rounds half to even); same as hazard_core.pyFixed. */
function pyFixed(x, d) {
  x = Number(x);
  if (!Number.isFinite(x)) return String(x);
  const ex = Math.abs(x).toFixed(Math.min(100, d + 30));
  const cut = ex.indexOf('.') + 1 + d;
  if (ex[cut] === '5' && /^0*$/.test(ex.slice(cut + 1))) {
    const down = Number(ex.slice(0, cut).replace(/\.$/, ''));
    const v = Number(ex[d ? cut - 1 : cut - 2]) % 2 === 0 ? down : down + 10 ** -d;
    return (x < 0 ? '-' : '') + v.toFixed(d);
  }
  return x.toFixed(d);
}

// ------------------------------------------------------------------ head (clap_head.json + clap_head.bin)
/** json: parsed clap_head.json; bin: ArrayBuffer | Uint8Array of clap_head.bin (little-endian float32). */
export function loadHead(json, bin) {
  if (!json || json.kind !== KIND) throw new Error(`unexpected model kind ${json && json.kind}`);
  const u8 = bin instanceof Uint8Array ? bin : new Uint8Array(bin);
  // copy into an aligned buffer (a Uint8Array view from node's fs may start at an odd offset)
  const f32 = new Float32Array(u8.slice().buffer);
  if (!new Uint8Array(new Uint16Array([1]).buffer)[0]) throw new Error('big-endian platform');
  const part = {};
  let end = 0;
  for (const p of json.layout) {
    const n = p.shape.reduce((a, b) => a * b, 1);
    part[p.name] = f32.subarray(p.offset, p.offset + n);
    end = Math.max(end, p.offset + n);
  }
  if (end !== f32.length) throw new Error(`clap_head.bin: ${f32.length} floats, layout says ${end}`);
  const fe = json.front_end;
  const D = json.layout.find((p) => p.name === 'mu').shape[0];
  const nsv = part.dual.length;
  const sv2 = new Float64Array(nsv);
  for (let j = 0; j < nsv; j++) {
    let s = 0;
    const o = j * D;
    for (let k = 0; k < D; k++) s += part.sv[o + k] * part.sv[o + k];
    sv2[j] = s;
  }
  // mel filterbank (n_fft/2+1 x n_mels) as Float64, with each filter's non-zero bin range (the bank is sparse)
  const nb = fe.n_fft / 2 + 1, nm = fe.n_mels;
  const fb = Float64Array.from(part.mel_fb);
  const lo = new Int32Array(nm).fill(nb), hi = new Int32Array(nm).fill(-1);
  for (let k = 0; k < nb; k++) {
    for (let m = 0; m < nm; m++) if (fb[k * nm + m] !== 0) { lo[m] = Math.min(lo[m], k); hi[m] = Math.max(hi[m], k); }
  }
  const N = fe.n_fft;
  const hann = new Float64Array(N);
  for (let i = 0; i < N; i++) hann[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / N);   // periodic, like sound_danger
  return {
    json, version: json.version, D, nsv, fe,
    // clap_head.json has scipy's filter * up in float64; scipy uses float32(filter) * float32(up) for a float32 input
    fir32: Float32Array.from(fe.fir, (v) => Math.fround(Math.fround(v / fe.resample_up) * fe.resample_up)),
    mu: Float64Array.from(part.mu), sd: Float64Array.from(part.sd), dual: Float64Array.from(part.dual), sv: part.sv, sv2,
    fb, fbLo: lo, fbHi: hi, hann, fft: fftTables(N / 2),
    gamma: json.gamma, b: json.b, platt: json.platt, cap: json.ratio_cap, limits: json.tier_limits, points: json.points,
  };
}

/** sha256 (hex) with SubtleCrypto (browser / node 20+); null when this context has none. */
export async function sha256hex(buf) {
  const c = globalThis.crypto;
  if (!(c && c.subtle)) return null;
  const d = new Uint8Array(await c.subtle.digest('SHA-256', buf));
  return [...d].map((v) => v.toString(16).padStart(2, '0')).join('');
}

// ------------------------------------------------------------------ front end (sound_danger.clap_features)
/**
 * 16 -> 48 kHz = scipy.signal.resample_poly(x, 3, 1): zero-stuff by 3, FIR, keep [half_len, half_len + 3n).
 * sound_danger passes a float32 window, and scipy then works in float32: the filter is cast to float32 before it is
 * multiplied by `up`, and each output is accumulated in float32, oldest input sample first. Done the same way here
 * (bit-identical to scipy 1.18 on random input), because the log-mel of near-silent bins (~-95 dB) is sensitive to it.
 */
export function resample48(head, x16) {
  const up = head.fe.resample_up, half = head.fe.fir_half_len;
  const h = head.fir32;
  const n = x16.length, L = h.length;
  const y = new Float64Array(up * n);
  const fr = Math.fround;
  for (let k = 0; k < y.length; k++) {
    const c = k + half;                        // index into the full convolution
    // c - up*i must be in [0, L): i in [ceil((c-L+1)/up), floor(c/up)] ∩ [0, n)
    const i1 = Math.min(n - 1, Math.floor(c / up));
    const i0 = Math.max(0, Math.ceil((c - L + 1) / up));
    let s = 0;
    for (let i = i0; i <= i1; i++) s = fr(s + fr(x16[i] * h[c - up * i]));
    y[k] = s;
  }
  return y;
}

function fftTables(n) {                       // complex radix-2 FFT of size n (= n_fft / 2) for the real-FFT trick
  const rev = new Uint32Array(n);
  const bits = Math.round(Math.log2(n));
  for (let i = 0; i < n; i++) { let r = 0; for (let b = 0; b < bits; b++) r |= ((i >> b) & 1) << (bits - 1 - b); rev[i] = r; }
  const cos = new Float64Array(n / 2), sin = new Float64Array(n / 2);
  for (let i = 0; i < n / 2; i++) { cos[i] = Math.cos(-2 * Math.PI * i / n); sin[i] = Math.sin(-2 * Math.PI * i / n); }
  const N = 2 * n;                             // twiddles of the full real FFT
  const wr = new Float64Array(n + 1), wi = new Float64Array(n + 1);
  for (let k = 0; k <= n; k++) { wr[k] = Math.cos(-2 * Math.PI * k / N); wi[k] = Math.sin(-2 * Math.PI * k / N); }
  return { n, rev, cos, sin, wr, wi, re: new Float64Array(n), im: new Float64Array(n) };
}

/** |rfft(frame)|^2 for a real frame of length 2n (Float64), via one complex FFT of size n. out: Float64Array(n+1). */
function rfftPower(t, frame, out) {
  const { n, rev, cos, sin, wr, wi, re, im } = t;
  for (let i = 0; i < n; i++) { const j = rev[i]; re[j] = frame[2 * i]; im[j] = frame[2 * i + 1]; }
  for (let size = 2; size <= n; size <<= 1) {
    const half = size >> 1, step = n / size;
    for (let s = 0; s < n; s += size) {
      for (let k = 0; k < half; k++) {
        const cr = cos[k * step], ci = sin[k * step];
        const a = s + k, b = a + half;
        const tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
        re[b] = re[a] - tr; im[b] = im[a] - ti;
        re[a] += tr; im[a] += ti;
      }
    }
  }
  for (let k = 0; k <= n; k++) {
    const a = re[k % n], b = im[k % n], c = re[(n - k) % n], d = im[(n - k) % n];
    const er = (a + c) / 2, ei = (b - d) / 2;          // even samples' spectrum
    const or = (b + d) / 2, oi = -(a - c) / 2;         // odd samples' spectrum
    const xr = er + wr[k] * or - wi[k] * oi, xi = ei + wr[k] * oi + wi[k] * or;
    out[k] = xr * xr + xi * xi;
  }
  return out;
}

/** One 16 kHz window -> the encoder input, Float32Array(frames * n_mels) row-major = shape [1, 1, 1001, 64]. */
export function clapFeatures(head, w16) {
  const fe = head.fe;
  const N = fe.n_fft, H = fe.hop, MAXS = fe.max_samples, nm = fe.n_mels, nb = N / 2 + 1;
  let x = resample48(head, w16);
  if (!x.length) throw new Error('empty window');
  const xs = new Float64Array(MAXS);                 // repeat whole copies to 10 s, then zero-pad (HF "repeatpad")
  if (x.length < MAXS) {
    const reps = Math.floor(MAXS / x.length);
    for (let r = 0; r < reps; r++) xs.set(x, r * x.length);
  } else {
    xs.set(x.subarray(0, MAXS));
  }
  x = null;
  const P = N / 2;                                   // reflect padding (numpy mode="reflect": edge not repeated)
  const xp = new Float64Array(MAXS + 2 * P);
  xp.set(xs, P);
  for (let i = 0; i < P; i++) { xp[i] = xs[P - i]; xp[P + MAXS + i] = xs[MAXS - 2 - i]; }
  const nfr = 1 + Math.floor((xp.length - N) / H);
  const out = new Float32Array(nfr * nm);
  const frame = new Float64Array(N), pw = new Float64Array(nb);
  const { fb, fbLo, fbHi, hann } = head;
  for (let f = 0; f < nfr; f++) {
    const o = f * H;
    for (let i = 0; i < N; i++) frame[i] = xp[o + i] * hann[i];
    rfftPower(head.fft, frame, pw);
    for (let m = 0; m < nm; m++) {
      let s = 0;
      for (let k = fbLo[m]; k <= fbHi[m]; k++) s += pw[k] * fb[k * nm + m];
      out[f * nm + m] = 10 * Math.log10(Math.max(s, 1e-10));
    }
  }
  return out;
}

/** sound_danger.windows: 1.5 s pieces; a last piece shorter than 0.75 s is dropped unless it is the only one. */
export function windows(x16, win = 24000) {
  const wins = [];
  for (let i = 0; i < x16.length; i += win) wins.push(x16.subarray(i, Math.min(i + win, x16.length)));
  if (wins.length > 1 && wins[wins.length - 1].length < Math.floor(win / 2)) wins.pop();
  return wins.filter((w) => w.length > 0);
}

// ------------------------------------------------------------------ SVM head + Platt (sound_danger.window_details)
/** One encoder embedding (D numbers) -> the SVM decision value. */
export function svmScore(head, emb) {
  const { D, nsv, mu, sd, sv, sv2, dual, gamma, b } = head;
  const x = new Float64Array(D);
  let xx = 0;
  for (let k = 0; k < D; k++) {
    const a = emb[k];
    x[k] = (Math.sign(a) * Math.sqrt(Math.abs(a)) - mu[k]) / sd[k];   // signed sqrt, standardised
    xx += x[k] * x[k];
  }
  let s = 0;
  for (let j = 0; j < nsv; j++) {
    const o = j * D;
    let dot = 0;
    for (let k = 0; k < D; k++) dot += x[k] * sv[o + k];
    s += Math.exp(-gamma * (sv2[j] - 2 * dot + xx)) * dual[j];
  }
  return s + b;
}

/** A window's SVM score -> the calibrated probability (sound_danger.window_probability). */
export function probability(head, score) {
  const [a, b] = head.platt;
  return sigmoid(a * Number(score) + b);
}

/** The report sound_danger.assess builds, from the per-window SVM scores (the event = the strongest window). */
export function assessScores(head, scores, areaRatio = null) {
  if (!scores || !scores.length) return null;
  let i = 0;
  for (let j = 1; j < scores.length; j++) if (scores[j] > scores[i]) i = j;
  const s = Number(scores[i]);
  const p = probability(head, s);
  const j = head.json;
  const t = threshold(j.base_threshold, areaRatio, head.cap);
  const tHigh = threshold(j.high_threshold, areaRatio, head.cap);
  const level = p >= tHigh ? 'high' : p >= t ? 'check' : 'none';
  const tier = areaTier(areaRatio, head.limits);
  const reasons = [];
  if (level !== 'none') {
    reasons.push(`המודל הקולי זיהה צליל שדומה לצרחה או למכה (ציון ${pyFixed(p * 100, 0)}%, סף באזור הזה ${pyFixed(t * 100, 0)}%). `
      + 'צחוק, קהל וספורט נשמעים לפעמים דומה - זה לא אישור לסכנה');
  }
  const ratio = tier !== 'unknown' ? Number(areaRatio) : null;
  if (tier === 'elevated' || tier === 'high') reasons.push(`${TIER_HE[tier]} (פי ${pyFixed(ratio, 1)} מהחציון): הרגישות לזיהוי קולי הוגברה`);
  return {
    model: head.version, probability: pyRound(p, 4), threshold: pyRound(t, 4), base_threshold: j.base_threshold,
    high_threshold: pyRound(tHigh, 4), area_ratio: ratio == null ? null : pyRound(ratio, 3), area_tier: tier,
    detected: level !== 'none', level, points: head.points[level], reasons, score: pyRound(s, 4),
  };
}

// ------------------------------------------------------------------ the model (encoder session + head)
export class ClapModel {
  /**
   * ort: the onnxruntime-web module; head: clap_head.json (parsed); bin: clap_head.bin bytes; onnx: clap_audio.onnx
   * bytes; wasmBinary: ort-wasm-simd-threaded.wasm bytes (so ORT fetches nothing itself); wasmPaths: where ORT may
   * look for its .wasm if wasmBinary is missing - always our own server (an object, so ORT keeps its bundled loader
   * and never imports a script from that path).
   */
  static async create({ ort, head, bin, onnx, wasmBinary = null, wasmPaths = null }) {
    const H = loadHead(head, bin);
    ort.env.wasm.numThreads = 1;               // one core, like the desktop (0.2 s / window there); no SharedArrayBuffer
    ort.env.wasm.proxy = false;
    if (wasmPaths) ort.env.wasm.wasmPaths = wasmPaths;
    if (wasmBinary) ort.env.wasm.wasmBinary = wasmBinary;
    const session = await ort.InferenceSession.create(onnx instanceof Uint8Array ? onnx : new Uint8Array(onnx), {
      executionProviders: ['wasm'], intraOpNumThreads: 1, interOpNumThreads: 1, graphOptimizationLevel: 'all',
    });
    if (!session.inputNames.includes(head.input_name)) throw new Error(`encoder input ${session.inputNames}`);
    return new ClapModel(ort, session, H);
  }

  constructor(ort, session, head) {
    this.ort = ort;
    this.session = session;
    this.head = head;
    this.version = head.version;
    this.output = session.outputNames[0];     // sound_danger: run(None, ...)[0] = the pooled 768-d embedding
  }

  /** encoder input (Float32Array 1001*64) -> embedding (Float32Array D) */
  async embed(features) {
    const shape = this.head.json.input_shape;
    const feeds = { [this.head.json.input_name]: new this.ort.Tensor('float32', features, shape) };
    const r = await this.session.run(feeds);
    const t = r[this.output];
    const out = Float32Array.from(t.data);
    for (const v of Object.values(r)) { try { v.dispose && v.dispose(); } catch { /* ignore */ } }
    return out;
  }

  /** x16 (Float32Array, 16 kHz) -> per-window SVM scores (null for empty audio) */
  async windowScores(x16) {
    const ws = windows(x16, this.head.fe.window);
    if (!ws.length) return null;
    const scores = [];
    for (const w of ws) scores.push(svmScore(this.head, await this.embed(clapFeatures(this.head, w))));
    return scores;
  }

  /** sound_danger.assess for the CLAP model (no fingerprint: the PWA has no false-alarm memory). null = no audio. */
  async assess(x16, areaRatio = null) {
    if (!x16 || !x16.length) return null;
    return assessScores(this.head, await this.windowScores(x16), areaRatio);
  }

  async release() {
    try { await this.session.release(); } catch { /* ignore */ }
  }
}
