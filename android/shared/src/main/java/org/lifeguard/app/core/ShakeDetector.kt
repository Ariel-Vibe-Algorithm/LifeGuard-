package org.lifeguard.app.core

import kotlin.math.sqrt

/**
 * "Shake the phone hard 3 times" -> SOS (silent or loud, from settings; off by default).
 *
 * Gravity is tracked with a slow low-pass filter; what is left is the hand's acceleration. A shake is counted when
 * that acceleration is >= thresholdG (2g) AND points the opposite way to the previous counted one (back-and-forth).
 * `needed` reversals (6 = 3 times back and forth) within windowMs, no more than maxGapMs apart, fire once; then
 * cooldown. Running / walking hit hard one way only (the other way is ~1g at most), a drop or a pothole is one or two
 * jolts: neither fires. Input as SensorEvent (m/s², epoch ms). Pure JVM, unit-tested.
 */
class ShakeDetector(
    private val thresholdG: Double = 2.0,
    val needed: Int = 6,
    private val windowMs: Long = 2_500,
    private val maxGapMs: Long = 700,
    private val minGapMs: Long = 80,
    private val cooldownMs: Long = 10_000,
) {
    private var gx = 0.0; private var gy = 0.0; private var gz = 0.0
    private var init = false
    private var ref: DoubleArray? = null
    private var lastSign = 0
    private var lastFlipT = Long.MIN_VALUE / 2
    private val flips = ArrayDeque<Long>()
    private var cooldownUntil = Long.MIN_VALUE / 2

    fun reset() { init = false; ref = null; lastSign = 0; flips.clear() }

    /** true = the shake gesture just completed */
    fun onSample(tMs: Long, x: Float, y: Float, z: Float): Boolean {
        val ax = x / G; val ay = y / G; val az = z / G
        if (!init) { gx = ax; gy = ay; gz = az; init = true; return false }
        gx += ALPHA * (ax - gx); gy += ALPHA * (ay - gy); gz += ALPHA * (az - gz)
        val lx = ax - gx; val ly = ay - gy; val lz = az - gz
        val mag = sqrt(lx * lx + ly * ly + lz * lz)
        if (tMs < cooldownUntil || mag < thresholdG) return false
        if (flips.isNotEmpty() && tMs - lastFlipT > maxGapMs) { flips.clear(); ref = null; lastSign = 0 }
        val r = ref ?: doubleArrayOf(lx / mag, ly / mag, lz / mag).also { ref = it }
        val sign = if (lx * r[0] + ly * r[1] + lz * r[2] >= 0) 1 else -1
        if (sign != lastSign && tMs - lastFlipT >= minGapMs) {
            flips.addLast(tMs); lastSign = sign; lastFlipT = tMs
            while (flips.isNotEmpty() && tMs - flips.first() > windowMs) flips.removeFirst()
            if (flips.size >= needed) {
                flips.clear(); ref = null; lastSign = 0
                cooldownUntil = tMs + cooldownMs
                return true
            }
        }
        return false
    }

    companion object {
        const val G = 9.80665
        private const val ALPHA = 0.03            // ~0.7 s gravity time constant at 50 Hz (SENSOR_DELAY_GAME)
        val MODES_HE = linkedMapOf("off" to "כבוי", "silent" to "התראה שקטה", "loud" to "התראה רועשת")
        const val EXPLAIN_HE = "מנערים את הטלפון חזק 3 פעמים הלוך-חזור (בתוך 2-3 שניות) והקריאה לעזרה נשלחת מיד, " +
            "כמו לחיצה על כפתור ה-SOS. שקטה: בלי צליל, נראית כמו אפליקציה רגילה. רועשת: עם צפירה. " +
            "ריצה, הליכה או מהמורה בכביש לא מפעילות את זה. עובד כשהאפליקציה פועלת ברקע."
    }
}
