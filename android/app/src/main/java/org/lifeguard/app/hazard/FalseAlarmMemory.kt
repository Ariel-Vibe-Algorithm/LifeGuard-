package org.lifeguard.app.hazard

import org.lifeguard.app.core.TextStore
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Base64
import kotlin.math.sqrt

/**
 * The danger-sound popup remembers what this user already marked "התראת שווא" - false_alarm_memory.py on the phone,
 * same rules and numbers (simulation: m3/false_alarm_memory.md).
 *
 * On "התראת שווא" for a danger_sound popup, the fingerprints of the windows that fired are kept (768 numbers each from
 * the CLAP encoder, not audio). A later "high" window with cosine >= SIMILARITY to one of them doesn't pop up, unless
 * its SVM score is >= SAFETY_FLOOR (a clearly stronger sound always alerts). Popup only: sound + motion, the
 * risk assessment and SOS never use it. Encrypted on this phone only (SecureStore), <= MAX_ITEMS for MAX_AGE_DAYS,
 * per model version. Stored as float16 like the desktop.
 */
class FalseAlarmMemory(private val store: TextStore, private val clock: () -> Double = { System.currentTimeMillis() / 1000.0 }) {
    private class Item(val ts: Double, val model: String, val fp: FloatArray)

    @Volatile private var cache: List<Item>? = null

    @Synchronized
    private fun load(): List<Item> = cache ?: runCatching {
        val o = JSONObject(store.read() ?: return@runCatching emptyList<Item>())
        val a = o.getJSONArray("items")
        List(a.length()) { a.getJSONObject(it).let { j -> Item(j.getDouble("ts"), j.getString("model"), unpack(j.getString("fp"))) } }
    }.getOrDefault(emptyList()).also { cache = it }      // unreadable memory = empty (never blocks an alert)

    @Synchronized
    private fun save(items: List<Item>) {
        val a = JSONArray()
        for (it in items) a.put(JSONObject().put("ts", it.ts).put("model", it.model).put("fp", pack(it.fp)))
        store.write(JSONObject().put("v", 1).put("items", a).toString())
        cache = items
    }

    private fun fresh(items: List<Item>, model: String?, now: Double) =
        items.filter { (model == null || it.model == model) && it.ts >= now - MAX_AGE_DAYS * 86400.0 }

    /** Remember these fingerprints as a false alarm. Returns how many are kept now. */
    @Synchronized
    fun add(fingerprints: List<FloatArray>, model: String): Int {
        val now = clock()
        val items = ArrayList(fresh(load(), model, now))
        for (f in fingerprints) {
            val n = norm(f)
            if (!n.isFinite() || n == 0.0) continue
            items += Item(now, model, unpack(pack(FloatArray(f.size) { (f[it] / n).toFloat() })))
        }
        val kept = items.takeLast(MAX_ITEMS)
        save(kept)
        return kept.size
    }

    /** true = a sound this user already marked false alarm, and not strong enough to override. */
    fun remembered(fingerprint: FloatArray?, score: Double?, model: String): Boolean {
        if (fingerprint == null || score == null || score >= SAFETY_FLOOR) return false
        val items = fresh(load(), model, clock())
        val n = norm(fingerprint)
        if (items.isEmpty() || !n.isFinite() || n == 0.0) return false
        return items.any { it.fp.size == fingerprint.size && dot(it.fp, fingerprint) / (n * norm(it.fp)).coerceAtLeast(1e-12) >= SIMILARITY }
    }

    fun count(model: String? = null): Int = fresh(load(), model, clock()).size

    @Synchronized
    fun clear() = save(emptyList())

    companion object {
        const val SIMILARITY = 0.8
        const val SAFETY_FLOOR = 1.3
        const val MAX_ITEMS = 100
        const val MAX_AGE_DAYS = 180

        private fun norm(f: FloatArray) = sqrt(f.fold(0.0) { s, v -> s + v.toDouble() * v })
        private fun dot(a: FloatArray, b: FloatArray): Double { var s = 0.0; for (i in a.indices) s += a[i].toDouble() * b[i]; return s }

        fun pack(f: FloatArray): String {
            val bb = ByteBuffer.allocate(f.size * 2).order(ByteOrder.LITTLE_ENDIAN)
            for (v in f) bb.putShort(toHalf(v))
            return Base64.getEncoder().encodeToString(bb.array())
        }

        fun unpack(s: String): FloatArray {
            val bb = ByteBuffer.wrap(Base64.getDecoder().decode(s)).order(ByteOrder.LITTLE_ENDIAN)
            return FloatArray(bb.remaining() / 2) { toFloat(bb.getShort()) }
        }

        /** IEEE half precision, round to nearest even (enough for unit vectors). */
        fun toHalf(f: Float): Short {
            val b = java.lang.Float.floatToIntBits(f)
            val sign = (b ushr 16) and 0x8000
            var v = (b and 0x7fffffff) + 0x1000                       // rounding
            if (v >= 0x47800000) return (sign or 0x7c00).toShort()     // too big / inf (NaN not expected)
            if (v >= 0x38800000) return (sign or ((v - 0x38000000) ushr 13)).toShort()
            if (v < 0x33000000) return sign.toShort()                  // too small -> 0
            v = (b and 0x7fffffff) ushr 23
            return (sign or ((((b and 0x7fffff) or 0x800000) + (0x800000 ushr (v - 102))) ushr (126 - v))).toShort()
        }

        fun toFloat(h: Short): Float {
            val x = h.toInt() and 0xffff
            val sign = (x and 0x8000) shl 16
            val e = (x ushr 10) and 0x1f
            val m = x and 0x3ff
            val bits = when {
                e == 0 -> return (if (sign != 0) -1f else 1f) * m * 5.9604645e-8f
                e == 31 -> sign or 0x7f800000 or (m shl 13)
                else -> sign or ((e + 112) shl 23) or (m shl 13)
            }
            return java.lang.Float.intBitsToFloat(bits)
        }
    }
}
