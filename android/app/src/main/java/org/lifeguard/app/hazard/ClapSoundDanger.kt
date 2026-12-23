package org.lifeguard.app.hazard

import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * The CLAP sound-danger model on the phone: a copy of sound_danger.py (desktop) for kind "clap_svm".
 *
 * 1.5 s windows at 16 kHz -> log-mel (16 -> 48 kHz, repeat-pad to 10 s, power mel in dB; [ClapFrontEnd]) -> CLAP audio
 * encoder (models/clap_audio.onnx, run by onnxruntime on the device: [ClapEncoder]) -> RBF-SVM head -> Platt
 * probability -> level none / check / high against the area-adjusted thresholds. Event score = the strongest window.
 *
 * Head + constants: models/clap_head.json + clap_head.bin (tools/build_clap_phone.py, from models/sound_danger_clap.npz).
 * Parity with Python: tests/web_e2e/fixtures/clap_parity.json (ClapSoundDangerTest). No audio is stored or sent.
 */
data class SoundDangerResult(
    val model: String,
    val probability: Double,
    val threshold: Double,
    val baseThreshold: Double,
    val highThreshold: Double,
    val areaRatio: Double?,
    val areaTier: String,
    val detected: Boolean,
    /** none / check / high */
    val level: String,
    val points: Int,
    /** the strongest window's SVM decision value */
    val score: Double,
    /** that window's point in the SVM's input space, length 1 (768 numbers, not audio): for the false-alarm memory */
    val fingerprint: FloatArray? = null,
)

/** features (1001 x 64 log-mel, row-major) -> the encoder's pooled 768-d embedding. */
fun interface ClapEncoder {
    fun embed(features: FloatArray): FloatArray
}

class ClapHead(json: String, bin: ByteArray) {
    val version: String
    val gamma: Double
    val b: Double
    val plattA: Double
    val plattB: Double
    val baseThreshold: Double
    val highThreshold: Double
    val ratioCap: Double
    val tierLimits: List<Pair<Double, String>>
    val points: Map<String, Int>
    val onnxAsset: String
    val onnxSha256: String
    val inputName: String

    // front end
    val srIn: Int
    val window: Int
    val nFft: Int
    val hop: Int
    val nMels: Int
    val maxSamples: Int
    val up: Int
    val firHalfLen: Int
    val fir: DoubleArray
    val melFb: Array<DoubleArray>      // [n_fft/2+1][n_mels]

    // SVM
    val mu: DoubleArray
    val sd: DoubleArray
    val dual: DoubleArray
    val sv: Array<DoubleArray>
    val sv2: DoubleArray

    init {
        val o = JSONObject(json)
        require(o.getString("kind") == "clap_svm") { "unexpected model kind ${o.optString("kind")}" }
        version = o.getString("version")
        gamma = o.getDouble("gamma"); b = o.getDouble("b")
        val pl = o.getJSONArray("platt"); plattA = pl.getDouble(0); plattB = pl.getDouble(1)
        baseThreshold = o.getDouble("base_threshold"); highThreshold = o.getDouble("high_threshold")
        ratioCap = o.getDouble("ratio_cap")
        val tl = o.getJSONArray("tier_limits")
        tierLimits = (0 until tl.length()).map { tl.getJSONArray(it).let { a -> a.getDouble(0) to a.getString(1) } }
        val pts = o.getJSONObject("points")
        points = pts.keys().asSequence().associateWith { pts.getInt(it) }
        onnxAsset = o.getString("onnx"); onnxSha256 = o.getString("onnx_sha256"); inputName = o.getString("input_name")
        val fe = o.getJSONObject("front_end")
        srIn = fe.getInt("sr_in"); window = fe.getInt("window"); nFft = fe.getInt("n_fft"); hop = fe.getInt("hop")
        nMels = fe.getInt("n_mels"); maxSamples = fe.getInt("max_samples"); up = fe.getInt("resample_up")
        firHalfLen = fe.getInt("fir_half_len")
        val f = fe.getJSONArray("fir"); fir = DoubleArray(f.length()) { f.getDouble(it) }

        val fb = ByteBuffer.wrap(bin).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        val parts = HashMap<String, Pair<Int, List<Int>>>()
        val lay = o.getJSONArray("layout")
        for (i in 0 until lay.length()) {
            val p = lay.getJSONObject(i); val sh = p.getJSONArray("shape")
            parts[p.getString("name")] = p.getInt("offset") to (0 until sh.length()).map { sh.getInt(it) }
        }
        fun vec(name: String): DoubleArray {
            val (off, shape) = parts.getValue(name)
            val n = shape.fold(1) { a, v -> a * v }
            return DoubleArray(n) { fb.get(off + it).toDouble() }
        }
        fun mat(name: String): Array<DoubleArray> {
            val (_, shape) = parts.getValue(name)
            val flat = vec(name); val c = shape[1]
            return Array(shape[0]) { r -> flat.copyOfRange(r * c, r * c + c) }
        }
        mu = vec("mu"); sd = vec("sd"); dual = vec("dual"); sv = mat("sv"); melFb = mat("mel_fb")
        sv2 = DoubleArray(sv.size) { r -> sv[r].sumOf { it * it } }
        require(melFb.size == nFft / 2 + 1 && melFb[0].size == nMels) { "mel filter bank shape" }
    }

    companion object {
        const val FRAMES = 1001
    }
}

/** sound_danger.clap_features, in double precision. */
class ClapFrontEnd(private val h: ClapHead) {
    private val hann = DoubleArray(h.nFft) { 0.5 - 0.5 * cos(2 * PI * it / h.nFft) }
    private val fft = RealFft(h.nFft)

    /** scipy.signal.resample_poly(x, 3, 1): zero-stuff, FIR, drop the filter's half length (output rounded to float32). */
    fun resample(x: FloatArray): DoubleArray {
        val n = x.size * h.up
        val y = DoubleArray(n)
        val taps = h.fir.size
        for (k in 0 until n) {
            var acc = 0.0
            // y[k] = sum_i fir[i] * up[k + half - i], up[m] = x[m / 3] when m % 3 == 0
            val top = k + h.firHalfLen
            var i = top % h.up                       // first i with (top - i) % up == 0
            while (i < taps) {
                val m = top - i
                if (m < 0) break
                if (m < n) acc += h.fir[i] * x[m / h.up]
                i += h.up
            }
            y[k] = acc.toFloat().toDouble()      // scipy keeps the float32 input's dtype: the desktop rounds here too
        }
        return y
    }

    fun features(w16: FloatArray): FloatArray {
        val x0 = resample(w16)
        val x = DoubleArray(h.maxSamples)
        if (x0.size < h.maxSamples) {
            val reps = h.maxSamples / x0.size
            for (r in 0 until reps) System.arraycopy(x0, 0, x, r * x0.size, x0.size)
        } else System.arraycopy(x0, 0, x, 0, h.maxSamples)
        val pad = h.nFft / 2
        val len = x.size + 2 * pad
        fun at(i: Int): Double {                     // numpy reflect padding (edge sample not repeated)
            val j = i - pad
            return when {
                j < 0 -> x[-j]
                j >= x.size -> x[2 * (x.size - 1) - j]
                else -> x[j]
            }
        }
        val frames = 1 + (len - h.nFft) / h.hop
        check(frames == ClapHead.FRAMES) { "frames $frames" }
        val out = FloatArray(frames * h.nMels)
        val re = DoubleArray(h.nFft)
        val power = DoubleArray(h.nFft / 2 + 1)
        for (t in 0 until frames) {
            val s = t * h.hop
            for (i in 0 until h.nFft) re[i] = at(s + i) * hann[i]
            fft.power(re, power)
            for (m in 0 until h.nMels) {
                var e = 0.0
                for (k in power.indices) { val w = h.melFb[k][m]; if (w != 0.0) e += power[k] * w }
                out[t * h.nMels + m] = (10.0 * log10(max(e, 1e-10))).toFloat()
            }
        }
        return out
    }
}

/** Radix-2 FFT of a real frame -> |X[k]|^2 for k = 0..n/2. */
class RealFft(private val n: Int) {
    private val levels = Integer.numberOfTrailingZeros(n)
    private val cosT = DoubleArray(n / 2) { cos(2 * PI * it / n) }
    private val sinT = DoubleArray(n / 2) { sin(2 * PI * it / n) }
    private val rev = IntArray(n) { Integer.reverse(it) ushr (32 - levels) }
    private val r = DoubleArray(n)
    private val im = DoubleArray(n)

    init { require(n > 1 && (n and (n - 1)) == 0) { "n must be a power of 2" } }

    fun power(x: DoubleArray, out: DoubleArray) {
        for (i in 0 until n) { r[rev[i]] = x[i]; im[rev[i]] = 0.0 }
        var size = 2
        while (size <= n) {
            val half = size / 2; val step = n / size
            var i = 0
            while (i < n) {
                var k = 0
                for (j in i until i + half) {
                    val l = j + half
                    val tr = r[l] * cosT[k] + im[l] * sinT[k]
                    val ti = -r[l] * sinT[k] + im[l] * cosT[k]
                    r[l] = r[j] - tr; im[l] = im[j] - ti
                    r[j] += tr; im[j] += ti
                    k += step
                }
                i += size
            }
            size *= 2
        }
        for (k in 0..n / 2) out[k] = r[k] * r[k] + im[k] * im[k]
    }
}

class ClapSoundDanger(val head: ClapHead, private val encoder: ClapEncoder) {
    val frontEnd = ClapFrontEnd(head)

    /** sound_danger.windows: 1.5 s pieces; a last piece shorter than half a window is dropped unless it is the only one. */
    fun windows(x16: FloatArray): List<FloatArray> {
        val w = head.window
        val out = ArrayList<FloatArray>()
        var i = 0
        while (i < x16.size) { out += x16.copyOfRange(i, min(x16.size, i + w)); i += w }
        if (out.size > 1 && out.last().size < w / 2) out.removeAt(out.size - 1)
        return out.filter { it.isNotEmpty() }
    }

    /** The SVM's input for one encoder embedding: signed sqrt, standardised. */
    fun standardize(emb: FloatArray) = DoubleArray(emb.size) { i ->
        val a = emb[i].toDouble()
        (Math.signum(a) * sqrt(abs(a)) - head.mu[i]) / head.sd[i]
    }

    /** The SVM decision value for one encoder embedding. */
    fun svmScore(emb: FloatArray): Double = svmScoreX(standardize(emb))

    private fun svmScoreX(x: DoubleArray): Double {
        val x2 = x.sumOf { it * it }
        var s = head.b
        for (r in head.sv.indices) {
            val v = head.sv[r]
            var dot = 0.0
            for (i in x.indices) dot += x[i] * v[i]
            s += head.dual[r] * exp(-head.gamma * (head.sv2[r] - 2 * dot + x2))
        }
        return s
    }

    fun windowScores(x16: FloatArray): DoubleArray = windowDetails(x16).map { it.first }.toDoubleArray()

    /** sound_danger.window_details: per window (SVM score, fingerprint = the SVM input scaled to length 1). */
    fun windowDetails(x16: FloatArray): List<Pair<Double, FloatArray>> = windows(x16).map { w ->
        val x = standardize(encoder.embed(frontEnd.features(w)))
        val n = sqrt(x.sumOf { it * it }).coerceAtLeast(1e-12)
        svmScoreX(x) to FloatArray(x.size) { (x[it] / n).toFloat() }
    }

    fun probability(score: Double) = sigmoid(head.plattA * score + head.plattB)

    fun areaTier(ratio: Double?): String {
        if (ratio == null || !ratio.isFinite()) return "unknown"
        for ((lim, name) in head.tierLimits) if (ratio >= lim) return name
        return "normal"
    }

    /** sound_danger.threshold: logit(t) = logit(base) - log(clamp(ratio, 1, cap)); unknown area = base. */
    fun threshold(base: Double, ratio: Double?): Double {
        val shift = if (ratio == null || !ratio.isFinite()) 0.0 else ln(min(max(ratio, 1.0), head.ratioCap))
        return sigmoid(logit(base) - shift)
    }

    fun levelOf(p: Double, ratio: Double?): String {
        val t = threshold(head.baseThreshold, ratio)
        val th = threshold(head.highThreshold, ratio)
        return if (p >= th) "high" else if (p >= t) "check" else "none"
    }

    /** sound_danger.assess for the CLAP model. null for empty audio. */
    fun assess(x16: FloatArray, areaRatio: Double? = null): SoundDangerResult? {
        val det = windowDetails(x16)
        if (det.isEmpty()) return null
        val best = det.maxBy { it.first }
        val s = best.first
        val p = probability(s)
        val tier = areaTier(areaRatio)
        val level = levelOf(p, areaRatio)
        return SoundDangerResult(head.version, p, threshold(head.baseThreshold, areaRatio), head.baseThreshold,
            threshold(head.highThreshold, areaRatio), if (tier == "unknown") null else areaRatio, tier,
            level != "none", level, head.points[level] ?: 0, s, best.second)
    }

    companion object {
        fun sigmoid(z: Double) = if (z >= 0) 1.0 / (1.0 + exp(-z)) else exp(z) / (1.0 + exp(z))
        fun logit(p0: Double): Double { val p = min(max(p0, 1e-6), 1 - 1e-6); return ln(p / (1 - p)) }
    }
}
