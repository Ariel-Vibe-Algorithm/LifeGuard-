package org.lifeguard.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.lifeguard.app.core.MotionFusion
import org.lifeguard.app.core.RiskScorer
import org.lifeguard.app.core.ShakeDetector
import org.lifeguard.app.core.VoiceConfirm
import kotlin.math.PI
import kotlin.math.sin

/** Shake-to-SOS, the spoken "כן", and crash detection. */
class QuickSosTest {
    private val G = 9.80665f

    /** 50 Hz samples: gravity on z + f(t) in g on the given axis */
    private fun feed(d: ShakeDetector, seconds: Double, t0: Long = 0, f: (Double) -> Triple<Double, Double, Double>): Long? {
        var t = t0
        while (t - t0 < seconds * 1000) {
            val (x, y, z) = f((t - t0) / 1000.0)
            if (d.onSample(t, (x * G).toFloat(), (y * G).toFloat(), ((1 + z) * G).toFloat())) return t
            t += 20
        }
        return null
    }

    @Test fun hard_back_and_forth_shake_fires_once() {
        val d = ShakeDetector()
        feed(d, 2.0) { Triple(0.0, 0.0, 0.0) }                                       // phone at rest
        val at = feed(d, 3.0, 2000) { s -> Triple(3.0 * sin(2 * PI * 4 * s), 0.0, 0.0) }   // 4 Hz, ±3g
        assertNotNull(at); assertTrue(at!! - 2000 < 2500)
        assertNull(feed(d, 3.0, at + 20) { s -> Triple(3.0 * sin(2 * PI * 4 * s), 0.0, 0.0) })   // cooldown
    }

    @Test fun running_walking_bumps_and_drops_do_not_fire() {
        // running: hard heel strikes upwards (+2.5g) 3 times a second, flight ~-1g
        val run = ShakeDetector()
        feed(run, 1.0) { Triple(0.0, 0.0, 0.0) }
        assertNull(feed(run, 20.0, 1000) { s ->
            val ph = (s * 3) % 1.0
            Triple(0.2 * sin(2 * PI * 1.5 * s), 0.0, if (ph < 0.12) 2.5 else if (ph < 0.5) -0.9 else 0.0)
        })
        // gentle shake (±1.2g) and a single pothole / drop
        val soft = ShakeDetector()
        feed(soft, 1.0) { Triple(0.0, 0.0, 0.0) }
        assertNull(feed(soft, 5.0, 1000) { s -> Triple(1.2 * sin(2 * PI * 4 * s), 0.0, 0.0) })
        val bump = ShakeDetector()
        feed(bump, 1.0) { Triple(0.0, 0.0, 0.0) }
        assertNull(feed(bump, 3.0, 1000) { s -> Triple(0.0, 0.0, if (s in 1.0..1.06) 4.0 else if (s in 1.06..1.12) -3.0 else 0.0) })
    }

    @Test fun voice_only_asks_for_help_never_cancels() {
        assertTrue(VoiceConfirm.isHelp(listOf("כן"), accident = true))
        assertTrue(VoiceConfirm.isHelp(listOf("כן כן!"), accident = true))
        assertTrue(VoiceConfirm.isHelp(listOf("עזרה"), accident = false))
        assertTrue(VoiceConfirm.isHelp(listOf("תעזרו לי"), accident = false))
        assertTrue(VoiceConfirm.isHelp(listOf("הצילו"), accident = false))
        assertTrue(VoiceConfirm.isHelp(listOf("אני צריך עזרה"), accident = false))
        assertTrue(VoiceConfirm.isHelp(listOf("yes", "yet"), accident = true))
        assertFalse(VoiceConfirm.isHelp(listOf("כן"), accident = false))        // "הכל בסדר?" - "כן" means OK
        assertFalse(VoiceConfirm.isHelp(listOf("לא, אני בסדר"), accident = true))
        assertFalse(VoiceConfirm.isHelp(listOf("כן... לא לא"), accident = true))
        assertFalse(VoiceConfirm.isHelp(listOf("אני בסדר", ""), accident = true))
        assertFalse(VoiceConfirm.isHelp(emptyList(), accident = true))
    }

    // ------------------------------------------------------------ crash
    private fun drive(m: MotionFusion, t0Sec: Double, mps: Double) {
        var lat = 32.08
        for (i in 0..5) { m.onLocation(t0Sec + i, lat, 34.78, mps); lat += mps / 111320.0 }
    }

    /** a hard hit at tMs (peak g) on top of a car's ~1g, then quiet; returns the first prompt */
    private fun hit(m: MotionFusion, tMs: Long, peak: Double): MotionFusion.Prompt? {
        var p: MotionFusion.Prompt? = null
        var t = tMs - 3000
        while (t < tMs + 4000) {
            val g = if (t in tMs..(tMs + 60)) peak else 1.0
            m.onAccel(t, 0f, 0f, (g * G).toFloat())?.let { p = p ?: it }
            t += 20
        }
        return p
    }

    @Test fun crash_at_driving_speed_asks_alone() {
        val m = MotionFusion(gyroAvailable = true)
        drive(m, 1000.0, 15.0)                                   // ~54 km/h
        val p = hit(m, 1_010_000, 6.0)
        assertNotNull(p)
        assertEquals(listOf("crash"), p!!.assessment.signals.map { it.source })
        assertTrue(RiskScorer.SOURCE_HE.containsKey("crash"))
    }

    @Test fun same_hit_while_not_driving_is_only_an_impact_signal() {
        val m = MotionFusion(gyroAvailable = true)
        drive(m, 1000.0, 1.2)                                    // walking
        assertNull(hit(m, 1_010_000, 6.0))                       // impact alone never asks
        val slow = MotionFusion(gyroAvailable = true)
        drive(slow, 1000.0, 15.0)
        assertNull(hit(slow, 1_060_000, 6.0))                    // 55 s after driving: too late for "crash"
        val soft = MotionFusion(gyroAvailable = true)
        drive(soft, 1000.0, 15.0)
        assertNull(hit(soft, 1_010_000, 3.5))                    // a pothole-size jolt (< 4g)
    }
}
