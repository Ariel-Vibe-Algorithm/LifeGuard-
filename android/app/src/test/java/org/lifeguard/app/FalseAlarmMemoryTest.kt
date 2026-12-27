package org.lifeguard.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.lifeguard.app.core.TextStore
import org.lifeguard.app.hazard.AlertManager
import org.lifeguard.app.hazard.FalseAlarmMemory
import org.lifeguard.app.hazard.HazardAlert
import org.lifeguard.app.hazard.HazardMonitor
import org.lifeguard.app.hazard.HazardPrefs
import org.lifeguard.app.hazard.HazardReport
import org.lifeguard.app.hazard.Quality
import org.lifeguard.app.hazard.SoundDangerResult
import kotlin.math.abs
import kotlin.math.sqrt
import kotlin.random.Random

/** FalseAlarmMemory = false_alarm_memory.py on the phone (same rules), and its use in HazardMonitor. */
class FalseAlarmMemoryTest {
    private class Mem : TextStore { var v: String? = null; override fun read() = v; override fun write(value: String?) { v = value } }

    private fun unit(seed: Int): FloatArray {
        val r = Random(seed); val f = FloatArray(768) { r.nextFloat() - 0.5f }
        val n = sqrt(f.sumOf { (it * it).toDouble() }).toFloat(); return FloatArray(768) { f[it] / n }
    }
    /** a vector with cosine ~c to a */
    private fun near(a: FloatArray, c: Double, seed: Int): FloatArray {
        val b = unit(seed); val d = a.indices.sumOf { (a[it] * b[it]).toDouble() }
        val o = FloatArray(768) { (b[it] - d * a[it]).toFloat() }; val n = sqrt(o.sumOf { (it * it).toDouble() })
        return FloatArray(768) { (c * a[it] + sqrt(1 - c * c) * o[it] / n).toFloat() }
    }

    @Test fun half_float_round_trip() {
        for (v in listOf(0f, 1f, -1f, 0.5f, 0.0361f, -0.0001f, 3e-6f, 0.99951f)) {
            val back = FalseAlarmMemory.toFloat(FalseAlarmMemory.toHalf(v))
            assertTrue("$v -> $back", abs(back - v) <= maxOf(abs(v) * 1e-3f, 6e-8f))
        }
        val f = unit(1); val g = FalseAlarmMemory.unpack(FalseAlarmMemory.pack(f))
        assertTrue(f.indices.sumOf { (f[it] * g[it]).toDouble() } > 0.9999)
    }

    @Test fun remembers_similar_sounds_with_the_desktop_rules() {
        var now = 1_000_000.0
        val store = Mem(); val m = FalseAlarmMemory(store) { now }
        val a = unit(7)
        assertFalse(m.remembered(a, 0.5, "v1"))
        assertEquals(1, m.add(listOf(a), "v1"))
        assertTrue(m.remembered(a, 0.5, "v1"))
        assertTrue(m.remembered(near(a, 0.85, 3), 0.5, "v1"))                 // cosine >= 0.8
        assertFalse(m.remembered(near(a, 0.7, 3), 0.5, "v1"))                 // not similar enough
        assertFalse(m.remembered(a, 1.3, "v1"))                               // safety floor: strong sound always alerts
        assertFalse(m.remembered(a, 0.5, "v2"))                               // another model version
        assertFalse(store.v!!.contains("\"fp\":[") )                          // packed, not a plain list
        assertTrue(FalseAlarmMemory(store) { now }.remembered(a, 0.5, "v1"))  // persisted
        now += 181 * 86400.0
        assertFalse(m.remembered(a, 0.5, "v1"))                               // older than 180 days
        assertEquals(0, m.count("v1"))
    }

    @Test fun keeps_at_most_100_and_clears() {
        val m = FalseAlarmMemory(Mem()) { 1e6 }
        assertEquals(100, m.add(List(130) { unit(it) }, "v1"))
        assertFalse(m.remembered(unit(0), 0.5, "v1"))                         // the oldest were dropped
        assertTrue(m.remembered(unit(129), 0.5, "v1"))
        m.clear(); assertEquals(0, m.count())
    }

    // ------------------------------------------------------------ HazardMonitor
    private fun sd(fp: FloatArray, score: Double = 1.0) = SoundDangerResult("v1", 0.8, 0.05, 0.05, 0.65, null, "unknown",
        true, "high", 3, score, fp)

    @Test fun monitor_skips_remembered_popups_and_hands_back_fingerprints() {
        val a = unit(11)
        val mem = FalseAlarmMemory(Mem()) { 1e6 }
        val shown = ArrayList<HazardAlert>()
        val on = HazardPrefs(dangerSoundListen = true, dangerSoundWalkOnly = false)
        var prefs = on
        var t = 1000.0
        val mon = HazardMonitor(analyze = { HazardReport("audio_intel_v1", "t", Quality("ok", ""), soundDanger = sd(a)) },
            onAlert = { _, x -> shown += x }, prefs = { prefs }, manager = AlertManager(clock = { t }),
            remembered = { mem.remembered(it.fingerprint, it.score, it.model) })
        val audio = FloatArray(24000) { 0.01f }
        mon.process(audio, t)
        assertEquals(1, shown.size)
        val fps = mon.forgetAlert(shown[0])
        assertTrue(fps.isNotEmpty() && fps.size <= HazardMonitor.MAX_FPS_PER_ALERT)
        mem.add(fps, "v1")
        assertTrue(mon.forgetAlert(shown[0]).isEmpty())                       // handed back once
        t += 3600.0
        mon.process(audio, t)
        assertEquals(1, shown.size)                                           // the same sound: no popup
        assertEquals(1L, mon.stats["remembered_false_alarm"])
        prefs = on.copy(dangerSoundMemory = false)                            // switch off -> alerts again
        t += 3600.0
        mon.process(audio, t)
        assertEquals(2, shown.size)
        assertEquals(on, HazardPrefs.fromJson(on.toJson()))
        assertTrue(HazardPrefs().dangerSoundMemory)
    }
}
