package org.lifeguard.app.hazard

import androidx.core.content.FileProvider
import org.json.JSONObject
import org.lifeguard.app.core.MotionSignal
import org.lifeguard.app.core.RiskAssessment
import java.io.File
import java.util.Locale

/**
 * Field test of sound + motion (m3/sound_motion_field_test/PROTOCOL.md): a log of numbers only, so every rule (sound
 * alone, motion alone, sound + motion) can be replayed afterwards on the same sessions (research_tools/sound_motion_report.py).
 *
 * Logged: every analysed 1.5 s window's CLAP score + level, every motion signal (fall / impact / struggle / ...), every
 * "הכל בסדר?" the fusion would ask, and the participant's "event now" marks. NOT logged: audio, location, names.
 * One JSON object per line in app-private storage (noBackupFilesDir), exported only when the participant taps "export".
 *
 * kind "staged": a staged scenario (padded, consenting). The fusion's question is logged but not shown, so a staged push
 * can never become a real SOS. kind "daily": an ordinary day; the app behaves exactly as usual (questions are shown).
 */
class FieldTestLog(private val dir: File, private val clock: () -> Long = System::currentTimeMillis) {
    @Volatile var kind: String? = null
        private set
    private var file: File? = null
    private var startedMs = 0L
    private val buf = StringBuilder()
    private var lastFlushMs = 0L
    @Volatile var marks = 0
        private set
    @Volatile var windows = 0L
        private set

    val active get() = kind != null
    /** staged sessions: log the question, don't show it (no path from a staged push to a real SOS) */
    val suppressPrompts get() = kind == "staged"

    @Synchronized
    fun start(kind: String, participant: String, phone: String, notes: Map<String, Any?> = emptyMap()): File {
        require(kind == "staged" || kind == "daily") { "kind" }
        require(participant.matches(Regex("[A-Za-z0-9_-]{1,16}"))) { "participant code: letters/digits only, no names" }
        if (active) stop()
        dir.mkdirs()
        startedMs = clock()
        val f = File(dir, "fieldtest_${participant}_${kind}_$startedMs.jsonl")
        file = f; this.kind = kind; marks = 0; windows = 0
        line(JSONObject().put("type", "start").put("kind", kind).put("participant", participant).put("phone", phone)
            .put("t0_ms", startedMs).put("notes", JSONObject(notes)))
        flush()
        return f
    }

    private fun t() = (clock() - startedMs) / 1000.0

    private fun line(o: JSONObject) { buf.append(o.toString()).append('\n') }

    @Synchronized
    private fun flushIfDue() { if (clock() - lastFlushMs >= 30_000 || buf.length > 64_000) flush() }

    @Synchronized
    fun flush() {
        val f = file ?: return
        if (buf.isNotEmpty()) { f.appendText(buf.toString()); buf.setLength(0) }
        lastFlushMs = clock()
    }

    /** one analysed window: the CLAP result (null = CLAP didn't run on it) */
    @Synchronized
    fun sound(sd: SoundDangerResult?) {
        if (!active) return
        windows++
        val o = JSONObject().put("type", "w").put("t", r(t(), 2))
        if (sd != null) o.put("s", r(sd.score, 4)).put("p", r(sd.probability, 4)).put("lv", sd.level)
        line(o); flushIfDue()
    }

    @Synchronized
    fun motion(s: MotionSignal) {
        if (!active) return
        line(JSONObject().put("type", "m").put("t", r((s.atMs - startedMs) / 1000.0, 2)).put("src", s.source)
            .put("c", r(s.confidence, 3)))
        flushIfDue()
    }

    @Synchronized
    fun prompt(a: RiskAssessment, shown: Boolean) {
        if (!active) return
        line(JSONObject().put("type", "q").put("t", r(t(), 2)).put("shown", shown)
            .put("sources", a.signals.map { it.source }.distinct().sorted().joinToString("+")).put("score", r(a.score, 2)))
        flush()
    }

    /** the participant's "event now" button (staged sessions: the moment of the push / grab) */
    @Synchronized
    fun mark(label: String = "event") {
        if (!active) return
        marks++
        line(JSONObject().put("type", "mark").put("t", r(t(), 2)).put("label", label))
        flush()
    }

    @Synchronized
    fun stop(): File? {
        if (!active) return null
        line(JSONObject().put("type", "stop").put("t", r(t(), 2)).put("windows", windows).put("marks", marks))
        flush()
        kind = null
        return file.also { file = null }
    }

    fun files(): List<File> = dir.listFiles { f -> f.name.startsWith("fieldtest_") && f.name.endsWith(".jsonl") }
        ?.sortedBy { it.name }.orEmpty()

    private fun r(x: Double, n: Int) = String.format(Locale.US, "%.${n}f", x).toDouble()
}

/** Its own FileProvider class: a manifest can't register androidx's FileProvider twice (identity photos use it). */
class FieldTestFileProvider : FileProvider()
