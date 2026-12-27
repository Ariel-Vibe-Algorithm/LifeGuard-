package org.lifeguard.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.lifeguard.app.core.MotionFusion
import org.lifeguard.app.core.MotionSignal
import org.lifeguard.app.core.RiskScorer
import org.lifeguard.app.hazard.AlertManager
import org.lifeguard.app.hazard.ClapEncoder
import org.lifeguard.app.hazard.ClapHead
import org.lifeguard.app.hazard.ClapSoundDanger
import org.lifeguard.app.hazard.HazardAlert
import org.lifeguard.app.hazard.HazardMonitor
import org.lifeguard.app.hazard.HazardPrefs
import org.lifeguard.app.hazard.HazardReport
import org.lifeguard.app.hazard.Quality
import org.lifeguard.app.hazard.SoundDangerResult
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Base64
import kotlin.math.abs

/**
 * The CLAP model on the phone == sound_danger.py. Input: tests/web_e2e/fixtures/clap_parity.json and models/clap_head.*
 * (tools/build_clap_phone.py). The encoder itself runs only on the device (onnxruntime-android): here the encoder
 * outputs that Python's onnxruntime produced for the same features stand in for it, and everything around it (resampling,
 * log-mel, windows, SVM head, Platt, area thresholds, levels) is compared. Then: the danger-sound popup rule and
 * sound + motion fusion.
 */
class ClapSoundDangerTest {
    private val root = File(System.getProperty("lifeguard.repo") ?: "../..")
    private val head = ClapHead(File(root, "models/clap_head.json").readText(), File(root, "models/clap_head.bin").readBytes())
    private val fx = JSONObject(File(root, "tests/web_e2e/fixtures/clap_parity.json").readText())

    private fun f32(b64: String): FloatArray {
        val fb = ByteBuffer.wrap(Base64.getDecoder().decode(b64)).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        return FloatArray(fb.remaining()).also { fb.get(it) }
    }

    /** Python's encoder outputs, looked up by the features the Kotlin front end produced (nearest match). */
    private fun fixtureEncoder(): ClapEncoder {
        val pairs = ArrayList<Pair<FloatArray, FloatArray>>()
        val clips = fx.getJSONObject("clips")
        for (k in clips.keys()) {
            val c = clips.getJSONObject(k)
            val fs = c.getJSONArray("features"); val es = c.getJSONArray("embeddings")
            for (i in 0 until fs.length()) pairs += f32(fs.getString(i)) to f32(es.getString(i))
        }
        return ClapEncoder { feat ->
            val best = pairs.minBy { (f, _) -> var d = 0.0; for (i in f.indices) d = maxOf(d, abs(f[i] - feat[i]).toDouble()); d }
            var d = 0.0; for (i in best.first.indices) d = maxOf(d, abs(best.first[i] - feat[i]).toDouble())
            check(d < 0.1) { "no fixture window matches these features ($d)" }
            best.second
        }
    }

    @Test fun front_end_windows_head_and_assess_match_python() {
        val model = ClapSoundDanger(head, fixtureEncoder())
        val clips = fx.getJSONObject("clips")
        // log-mel: tight where there is sound; near the floor (< -80 dB, energy ~1e-8) float32 rounding in scipy's
        // resampler is itself ~1e-7, so a few hundredths of a dB there are noise, not a different front end
        var worstFeat = 0.0; var worstQuiet = 0.0; var worstScore = 0.0
        for (k in clips.keys()) {
            val c = clips.getJSONObject(k)
            val x = f32(c.getString("x16"))
            val ws = model.windows(x)
            val sizes = c.getJSONArray("window_sizes")
            assertEquals(k, sizes.length(), ws.size)
            for (i in ws.indices) {
                assertEquals(k, sizes.getInt(i), ws[i].size)
                val mine = model.frontEnd.features(ws[i]); val ref = f32(c.getJSONArray("features").getString(i))
                assertEquals(ref.size, mine.size)
                for (j in ref.indices) {
                    val d = abs(ref[j] - mine[j]).toDouble()
                    if (ref[j] > -80f) worstFeat = maxOf(worstFeat, d) else worstQuiet = maxOf(worstQuiet, d)
                }
                val s = model.svmScore(f32(c.getJSONArray("embeddings").getString(i)))
                worstScore = maxOf(worstScore, abs(s - c.getJSONArray("scores").getDouble(i)))
            }
            for (r in listOf<Double?>(null, 1.7, 2.5)) {
                val ref = c.getJSONObject("assess").getJSONObject(if (r == null) "None" else r.toString())
                val a = model.assess(x, r)!!
                assertEquals("$k $r", ref.getString("level"), a.level)
                assertEquals("$k $r", ref.getBoolean("detected"), a.detected)
                assertEquals("$k $r", ref.getString("area_tier"), a.areaTier)
                assertEquals("$k $r", ref.getDouble("probability"), a.probability, 1e-4)
                assertEquals("$k $r", ref.getDouble("threshold"), a.threshold, 1e-4)
                assertEquals("$k $r", ref.getInt("points"), a.points)
            }
        }
        assertTrue("log-mel max diff $worstFeat dB", worstFeat < 0.01)
        assertTrue("log-mel max diff below -80 dB: $worstQuiet dB", worstQuiet < 0.05)
        assertTrue("SVM score max diff $worstScore", worstScore < 1e-4)
        assertNull(model.assess(FloatArray(0)))
    }

    @Test fun probability_thresholds_and_levels_match_python_sweep() {
        val model = ClapSoundDanger(head) { FloatArray(768) }
        val sweep = fx.getJSONArray("sweep")
        for (i in 0 until sweep.length()) {
            val row = sweep.getJSONObject(i)
            val p = model.probability(row.getDouble("score"))
            assertEquals(row.getDouble("probability"), p, 1e-12)
            for (r in listOf<Double?>(null, 1.2, 1.7, 2.5, 9.0)) {
                val ref = row.getJSONObject(if (r == null) "None" else r.toString())
                assertEquals(ref.getDouble("threshold"), model.threshold(head.baseThreshold, r), 1e-9)
                assertEquals(ref.getDouble("high_threshold"), model.threshold(head.highThreshold, r), 1e-9)
                assertEquals(ref.getString("tier"), model.areaTier(r))
                assertEquals("score ${row.getDouble("score")} ratio $r", ref.getString("level"), model.levelOf(p, r))
            }
        }
    }

    // ------------------------------------------------------------ the listener rule + sound + motion
    private fun sd(level: String, p: Double = 0.8) = SoundDangerResult("clap-test", p, 0.05, 0.05, 0.65, null, "unknown",
        level != "none", level, mapOf("none" to 0, "check" to 1, "high" to 3).getValue(level), 1.0)

    private fun rep(s: SoundDangerResult?) = HazardReport("audio_intel_v1", "t", Quality("ok", ""), soundDanger = s)

    private fun audio() = FloatArray(24000) { (Math.sin(it * 0.3) * 0.05).toFloat() }

    private class Rig(val mon: HazardMonitor, val shown: MutableList<HazardAlert>, val sounds: MutableList<SoundDangerResult>)

    private fun rig(s: SoundDangerResult?, prefs: HazardPrefs, walking: Boolean = false): Rig {
        val shown = ArrayList<HazardAlert>(); val sounds = ArrayList<SoundDangerResult>()
        val mon = HazardMonitor(analyze = { rep(s) }, onAlert = { _, a -> shown += a }, prefs = { prefs },
            manager = AlertManager(clock = { 1000.0 }), walking = { walking }, onSoundDanger = { x, _ -> sounds += x })
        return Rig(mon, shown, sounds)
    }

    @Test fun danger_sound_popup_is_opt_in_high_only_and_walk_only_by_default() {
        assertFalse(HazardPrefs().dangerSoundListen)
        assertTrue(HazardPrefs().dangerSoundWalkOnly && HazardPrefs().soundMotion)
        assertTrue(rig(sd("high"), HazardPrefs()).also { it.mon.process(audio(), 1000.0) }.shown.isEmpty())   // default off
        val on = HazardPrefs(dangerSoundListen = true)
        assertTrue(rig(sd("high"), on).also { it.mon.process(audio(), 1000.0) }.shown.isEmpty())             // at home
        val walk = rig(sd("high"), on, walking = true).also { it.mon.process(audio(), 1000.0) }
        assertEquals(listOf("danger_sound"), walk.shown.map { it.category })                                   // on the way
        val always = rig(sd("high"), on.copy(dangerSoundWalkOnly = false)).also { it.mon.process(audio(), 1000.0) }
        assertEquals(1, always.shown.size)
        assertTrue(rig(sd("check"), on, walking = true).also { it.mon.process(audio(), 1000.0) }.shown.isEmpty())  // check: no popup
        val r = HazardPrefs.fromJson(on.toJson())
        assertEquals(on, r)
    }

    @Test fun check_and_high_go_to_sound_motion_none_does_not() {
        for (lvl in listOf("check", "high")) assertEquals(lvl, rig(sd(lvl), HazardPrefs()).also { it.mon.process(audio(), 1000.0) }.sounds.single().level)
        assertTrue(rig(sd("none"), HazardPrefs()).also { it.mon.process(audio(), 1000.0) }.sounds.isEmpty())
        assertTrue(rig(null, HazardPrefs()).also { it.mon.process(audio(), 1000.0) }.sounds.isEmpty())
    }

    @Test fun sound_alone_never_asks_with_a_motion_signal_it_does() {
        val f = MotionFusion()
        assertNull(f.addExternal(MotionSignal("danger_sound", 0.5, 1_000, "צליל")))
        assertNull(f.addExternal(MotionSignal("danger_sound", 0.75, 20_000, "צליל")))       // same kind twice: still no
        val p = f.addExternal(MotionSignal("impact", 0.7, 50_000, "מכה חזקה 4.0g"))!!
        assertTrue(p.assessment.promptTextHe().contains("צליל סכנה"))
        assertTrue(p.assessment.promptTextHe().contains("מכה חזקה"))
        val g = MotionFusion()
        g.addExternal(MotionSignal("danger_sound", 0.5, 1_000, "צליל"))
        assertNull(g.addExternal(MotionSignal("impact", 0.7, 1_000 + 91_000, "מכה")))       // more than 90 s apart: no
    }

    @Test fun sound_plus_motion_scores_higher_than_motion_pair_without_sound() {
        val both = RiskScorer.assess(listOf(MotionSignal("danger_sound", 0.5, 0, "s"), MotionSignal("struggle", 0.6, 0, "m")))
        val soundAlone = RiskScorer.assess(listOf(MotionSignal("danger_sound", 0.5, 0, "s")))
        assertTrue(both.score > soundAlone.score)
        assertEquals("צליל סכנה (צרחה / מכה)", RiskScorer.SOURCE_HE["danger_sound"])
        assertTrue(both.toJson().toString().contains("danger_sound"))
    }
}
