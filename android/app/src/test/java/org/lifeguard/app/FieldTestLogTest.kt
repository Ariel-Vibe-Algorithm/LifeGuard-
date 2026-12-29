package org.lifeguard.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.lifeguard.app.core.MotionSignal
import org.lifeguard.app.core.RiskScorer
import org.lifeguard.app.hazard.FieldTestLog
import org.lifeguard.app.hazard.SoundDangerResult

/** The sound + motion field-test log: numbers only, staged questions never shown, participant codes not names. */
class FieldTestLogTest {
    @get:Rule val tmp = TemporaryFolder()

    private var now = 1_000_000L
    private fun sd(level: String) = SoundDangerResult("clap", 0.7, 0.05, 0.05, 0.65, null, "unknown", level != "none", level, 1, 0.31234)

    @Test fun logs_numbers_only_and_replays() {
        val log = FieldTestLog(tmp.root) { now }
        assertFalse(log.active)
        log.sound(sd("high"))                                                  // not started: nothing
        val f = log.start("staged", "p01", "Pixel 7", mapOf("gyro" to true))
        assertTrue(log.active && log.suppressPrompts)
        now += 1500; log.sound(sd("check"))
        now += 1500; log.sound(null)
        log.motion(MotionSignal("impact", 0.7, now - 200, "מכה חזקה 4.1g ליד הבית של דנה"))
        log.mark()
        log.prompt(RiskScorer.assess(listOf(MotionSignal("danger_sound", 0.5, now, "s"), MotionSignal("impact", 0.7, now, "m"))), shown = false)
        now += 1000
        assertEquals(f, log.stop())
        assertNull(log.stop())
        val lines = f.readLines().map { JSONObject(it) }
        assertEquals(listOf("start", "w", "w", "m", "mark", "q", "stop"), lines.map { it.getString("type") })
        assertEquals("check", lines[1].getString("lv")); assertEquals(0.3123, lines[1].getDouble("s"), 1e-9)
        assertFalse(lines[2].has("s"))                                           // CLAP didn't run on that window
        assertEquals(2.8, lines[3].getDouble("t"), 1e-9)
        assertEquals("danger_sound+impact", lines[5].getString("sources"))
        assertFalse(lines[5].getBoolean("shown"))
        val text = f.readText()
        assertFalse(text.contains("דנה") || text.contains("reason"))           // free-text reasons are never logged
        assertEquals(2, lines.last().getInt("windows")); assertEquals(1, lines.last().getInt("marks"))
        assertEquals(listOf(f), log.files())
    }

    @Test fun daily_shows_questions_and_codes_are_not_names() {
        val log = FieldTestLog(tmp.root) { now }
        log.start("daily", "p02", "x")
        assertFalse(log.suppressPrompts)
        log.stop()
        for (bad in listOf("Dana Cohen", "", "דנה", "a".repeat(17))) {
            try { log.start("daily", bad, "x"); throw AssertionError("accepted $bad") } catch (e: IllegalArgumentException) { }
        }
        try { log.start("party", "p03", "x"); throw AssertionError("accepted kind") } catch (e: IllegalArgumentException) { }
    }
}
