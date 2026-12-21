package org.lifeguard.app.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.widget.EditText
import androidx.core.content.FileProvider
import org.lifeguard.app.LG
import java.io.File
import android.view.View
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.google.android.material.materialswitch.MaterialSwitch
import org.lifeguard.app.R
import org.lifeguard.app.hazard.HazardAlerts
import org.lifeguard.app.hazard.HazardPrefs
import org.lifeguard.app.hazard.HazardRuntime
import org.lifeguard.app.service.LifeGuardService

/** הטקסטים של קטע ההגדרות (settings_ui._build_hazard_section ב-Windows + מה שייחודי לטלפון). */
object HazardSettingsText {
    const val EXPLAIN = "כשה-AI מזהה צליל שעשוי להעיד על סכנה (ירי, פיצוץ, שבירה, צרחה...) מופיעה התראה עם אפשרויות: " +
        "SOS, מקום בטוח, התראה לאנשי הקשר, חיוג לחירום, התראת שווא. ה-AI לעולם לא מפעיל SOS לבד, ולא פונה לאיש בלי לחיצה ואישור."
    const val POPUPS = "חלונות קופצים על סכנה שזוהתה"
    const val GUNSHOT = "ניסיוני: חלון על ירי גם בזיהוי ברקע (זיקוקים ותופים מזוהים לפעמים כירי)"
    const val DANGER_SOUND = "ניסיוני: חלון על צרחה / מכה גם בזיהוי ברקע (עלול להתריע על צחוק, קהל וספורט)"
    const val DANGER_WALK = "    רק בזמן ליווי (מומלץ)"
    const val DANGER_WALK_EXPLAIN = "למה רק בדרך? ברחוב ובתחבורה ציבורית הזיהוי כמעט לא טועה (אפס התראות שווא ב-4.7 שעות של " +
        "רעשי רחוב, אוטובוס ותחנה), אבל בבית ובאירועים צחוק, ספורט וילדים מקפיצים בטעות כ-19 חלונות בשעה. כך החלון קופץ רק " +
        "כשאת/ה באמת בדרך, ולא מתרגלים להתעלם ממנו."
    const val MEMORY = "ללמוד מ\"התראת שווא\": לא להתריע שוב על צליל שכבר סימנת"
    const val MEMORY_NOTE = "זכורים כרגע %d קטעי צליל. נשמרת רק \"טביעת קול\" מספרית, לא הקלטה, מוצפנת ורק בטלפון הזה. " +
        "צליל חזק וברור במיוחד יתריע תמיד, גם אם דומה למה שסימנת. " +
        "בבדיקה: פי 2 פחות התראות חוזרות על אותו צליל, ובממוצע פחות מ-1 מכל 1,000 סכנות אמיתיות הוסתרה."
    const val MEMORY_CLEAR = "לשכוח הכל"
    const val SOUND_MOTION = "קול + תנועה: צרחה או מכה יחד עם מכה, נפילה או מאבק -> \"הכל בסדר?\""
    const val SOUND_MOTION_EXPLAIN = "הטלפון מחבר בין מה שהוא שומע למה שהוא מרגיש. צליל לבד לא שואל כלום, ותנועה לבד עובדת כמו " +
        "קודם; רק כששניהם קורים בתוך דקה וחצי מופיעה השאלה \"הכל בסדר?\", ו-SOS נשלח רק אם אין תשובה. כך אפשר להקשיב " +
        "ברגישות גבוהה (המודל תופס 95% מהצרחות והמכות) בלי שצחוק בבית יקפיץ שאלות. דורש את הזיהוי ברקע ואת זיהוי הנפילות. " +
        "בשלב ניסוי: עוד לא נמדד על אירועים אמיתיים."
    const val FIELD_TITLE = "ניסוי שטח: קול + תנועה (לצוות בלבד)"
    const val FIELD_EXPLAIN = "נרשמים רק מספרים: ציון הקול לכל חלון, אותות התנועה, וה\"הכל בסדר?\" שהיה נשאל. בלי אודיו, בלי " +
        "מיקום ובלי שמות. בתרחיש מבוים השאלה נרשמת אבל לא מוצגת, כך שדחיפה מבוימת לא יכולה להפוך ל-SOS אמיתי. ביום רגיל " +
        "האפליקציה עובדת בדיוק כרגיל. דורש את הזיהוי ברקע ואת זיהוי הנפילות. ההוראות: m3/sound_motion_field_test/PROTOCOL.md"
    const val FIELD_STAGED = "התחלת תרחיש מבוים"
    const val FIELD_DAILY = "התחלת יום רגיל"
    const val FIELD_MARK = "אירוע עכשיו"
    const val FIELD_STOP = "עצירה"
    const val FIELD_EXPORT = "ייצוא הקבצים"
    const val FIELD_CODE = "קוד משתתף/ת (אותיות/ספרות, בלי שם):"
    const val FIELD_NEEDS = "קודם צריך להפעיל את הזיהוי ברקע ואת זיהוי הנפילות"
    const val SOUND = "צליל התראה"
    const val VIBRATION = "רטט"
    const val MIN_SEVERITY = "להציג מ:"
    const val LANGUAGE = "שפת החלון:"
    const val BACKGROUND = "זיהוי סכנה ברקע"
    const val BACKGROUND_EXPLAIN = "כבוי כברירת מחדל, כי כשהוא פועל LifeGuard מחזיק את המיקרופון פתוח ברקע: סמל המיקרופון של " +
        "אנדרואיד יופיע וצריכת הסוללה תעלה מעט. הקול מנותח רק במכשיר, בחלונות של 1.5 שניות; קטעים שקטים מדולגים; שום " +
        "אודיו לא נשמר ולא נשלח. בזמן SOS עם תיעוד שמע הזיהוי מושהה. אפשר לכבות בכל רגע."
    const val BACKGROUND_CONFIRM = "להפעיל זיהוי סכנה ברקע?\n\nLifeGuard יחזיק את המיקרופון פתוח כל עוד השירות פועל (גם " +
        "כשהאפליקציה סגורה) וינתח את הקול במכשיר בלבד. שום אודיו לא נשמר ולא נשלח, והזיהוי לעולם לא מפעיל SOS לבד.\n\n" +
        "אנדרואיד יבקש הרשאת מיקרופון אם עוד לא ניתנה."
    const val ALWAYS_ON = "כשהחלונות כבויים: הזיהוי ממשיך לרוץ ונרשם (בלי חלון). נשארות פעילות תמיד, בלי קשר להגדרות האלה: " +
        "ה-SOS וההתראות שלו, \"הכל בסדר?\" עם הספירה לאחור אחרי נפילה, קריאות מאנשי הקשר והתראות מהשרת."
    const val SAVED = "נשמר (מוצפן, במכשיר הזה)"
    const val NO_MIC = "בלי הרשאת מיקרופון הזיהוי ברקע לא יכול לפעול - נשאר כבוי"
    val LANGS = linkedMapOf("he" to "עברית", "en" to "English")
}

/**
 * קטע "התראות סכנה מ-AI" בהגדרות: חלונות (ברירת מחדל פעיל), צליל, רטט, חומרה מינימלית (בינונית), שפה,
 * וזיהוי ברקע (ברירת מחדל כבוי). כל שינוי נשמר מיד, מוצפן (SecureStore / Keystore), ושורד הפעלה מחדש.
 */
class HazardSettingsSection(
    private val a: AppCompatActivity,
    private val box: LinearLayout,
    /** בקשת RECORD_AUDIO (ActivityResultLauncher של המסך) */
    private val requestMic: () -> Unit,
) {
    private lateinit var status: android.widget.TextView
    private lateinit var listen: android.widget.TextView
    private lateinit var bgSwitch: MaterialSwitch

    private fun prefs() = HazardRuntime.prefs()

    private fun save(p: HazardPrefs, restartService: Boolean = false) {
        runCatching { HazardRuntime.prefsStore.save(p) }
            .onSuccess { status.text = HazardSettingsText.SAVED }
            .onFailure { status.text = "לא נשמר: ${it.message}" }
        if (restartService) LifeGuardService.start(a)
        renderListen()
    }

    private fun switch(text: String, checked: Boolean, onChange: (Boolean) -> Unit) = MaterialSwitch(a).apply {
        this.text = text
        isChecked = checked
        setOnCheckedChangeListener { _, v -> onChange(v) }
    }

    private fun separator() = View(a).apply {
        setBackgroundColor(Ui.color(a, R.color.lg_separator))
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(a, 1))
    }

    private fun radios(options: Map<String, String>, selected: String, onPick: (String) -> Unit) = RadioGroup(a).apply {
        orientation = RadioGroup.VERTICAL
        for ((key, label) in options) {
            val rb = RadioButton(a).apply { id = View.generateViewId(); tag = key; text = label; textSize = 15f }
            addView(rb)
            if (key == selected) check(rb.id)
        }
        setOnCheckedChangeListener { g, id -> (g.findViewById<RadioButton>(id)?.tag as? String)?.let(onPick) }
    }

    private lateinit var memoryNote: android.widget.TextView

    private fun renderMemory() {
        val n = runCatching { HazardRuntime.faMemory.count() }.getOrDefault(0)
        memoryNote.text = HazardSettingsText.MEMORY_NOTE.format(n)
    }

    fun build() {
        val p = prefs()
        box.addView(Ui.text(a, HazardSettingsText.EXPLAIN, 14f, color = Ui.gray(a), topDp = 0))
        box.addView(switch(HazardSettingsText.POPUPS, p.popups) { save(prefs().copy(popups = it)) })
        box.addView(separator())
        box.addView(switch(HazardSettingsText.GUNSHOT, p.gunshotListen) { save(prefs().copy(gunshotListen = it)) })
        box.addView(separator())
        box.addView(switch(HazardSettingsText.DANGER_SOUND, p.dangerSoundListen) { save(prefs().copy(dangerSoundListen = it)) })
        box.addView(switch(HazardSettingsText.DANGER_WALK, p.dangerSoundWalkOnly) { save(prefs().copy(dangerSoundWalkOnly = it)) })
        box.addView(Ui.text(a, HazardSettingsText.DANGER_WALK_EXPLAIN, 13f, color = Ui.gray(a), topDp = 0))
        box.addView(switch(HazardSettingsText.MEMORY, p.dangerSoundMemory) { save(prefs().copy(dangerSoundMemory = it)) })
        memoryNote = Ui.text(a, "", 13f, color = Ui.gray(a), topDp = 0)
        box.addView(memoryNote)
        box.addView(Ui.button(a, HazardSettingsText.MEMORY_CLEAR, outlined = true) {
            runCatching { HazardRuntime.faMemory.clear() }; renderMemory()
        })
        renderMemory()
        box.addView(separator())
        box.addView(switch(HazardSettingsText.SOUND_MOTION, p.soundMotion) { save(prefs().copy(soundMotion = it)) })
        box.addView(Ui.text(a, HazardSettingsText.SOUND_MOTION_EXPLAIN, 13f, color = Ui.gray(a), topDp = 0))
        box.addView(separator())
        box.addView(switch(HazardSettingsText.SOUND, p.sound) { save(prefs().copy(sound = it)) })
        box.addView(separator())
        box.addView(switch(HazardSettingsText.VIBRATION, p.vibration) { save(prefs().copy(vibration = it)) })
        box.addView(Ui.text(a, HazardSettingsText.MIN_SEVERITY, 14f, bold = true, topDp = 12))
        box.addView(radios(HazardAlerts.MIN_SEVERITY_OPTIONS, p.minSeverity) { save(prefs().copy(minSeverity = it)) })
        box.addView(Ui.text(a, HazardSettingsText.LANGUAGE, 14f, bold = true, topDp = 8))
        box.addView(radios(HazardSettingsText.LANGS, p.language) { save(prefs().copy(language = it)) })
        box.addView(separator().apply { (layoutParams as LinearLayout.LayoutParams).topMargin = Ui.dp(a, 8) })
        bgSwitch = switch(HazardSettingsText.BACKGROUND, p.background) { onBackgroundToggle(it) }
        box.addView(bgSwitch)
        box.addView(Ui.text(a, HazardSettingsText.BACKGROUND_EXPLAIN, 13f, color = Ui.gray(a), topDp = 0))
        listen = Ui.text(a, "", 13f, topDp = 6).apply { accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        box.addView(listen)
        box.addView(Ui.text(a, HazardSettingsText.ALWAYS_ON, 13f, color = Ui.gray(a), topDp = 8))
        buildFieldTest()
        status = Ui.text(a, "", 13f, color = Ui.gray(a), topDp = 4).apply { accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        box.addView(status)
        renderListen()
    }

    // ------------------------------------------------------------ field test (FieldTest.kt)
    private lateinit var fieldStatus: android.widget.TextView

    private fun buildFieldTest() {
        box.addView(separator().apply { (layoutParams as LinearLayout.LayoutParams).topMargin = Ui.dp(a, 12) })
        box.addView(Ui.text(a, HazardSettingsText.FIELD_TITLE, 14f, bold = true, topDp = 8))
        box.addView(Ui.text(a, HazardSettingsText.FIELD_EXPLAIN, 13f, color = Ui.gray(a), topDp = 0))
        fieldStatus = Ui.text(a, "", 13f, topDp = 4).apply { accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE }
        box.addView(fieldStatus)
        val r1 = Ui.row(a)
        r1.addView(Ui.button(a, HazardSettingsText.FIELD_STAGED, outlined = true) { startField("staged") })
        r1.addView(Ui.button(a, HazardSettingsText.FIELD_DAILY, outlined = true) { startField("daily") })
        box.addView(r1)
        val r2 = Ui.row(a)
        r2.addView(Ui.button(a, HazardSettingsText.FIELD_MARK) { HazardRuntime.fieldTest.mark(); renderField() })
        r2.addView(Ui.button(a, HazardSettingsText.FIELD_STOP, outlined = true) { HazardRuntime.fieldTest.stop(); renderField() })
        r2.addView(Ui.button(a, HazardSettingsText.FIELD_EXPORT, outlined = true) { exportField() })
        box.addView(r2)
        renderField()
    }

    private fun startField(kind: String) {
        if (!prefs().background || !LG.store.fallDetection) { fieldStatus.text = HazardSettingsText.FIELD_NEEDS; return }
        val input = EditText(a).apply { hint = "p01" }
        AlertDialog.Builder(a).setTitle(HazardSettingsText.FIELD_CODE).setView(input)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                runCatching {
                    HazardRuntime.fieldTest.start(kind, input.text.toString().trim(), Build.MODEL,
                        mapOf("gyro" to LG.motion.gyroAvailable, "clap" to (HazardRuntime.clap != null)))
                }.onFailure { fieldStatus.text = it.message }
                renderField()
            }.setNegativeButton(android.R.string.cancel, null).show()
    }

    private fun renderField() {
        val ft = HazardRuntime.fieldTest
        fieldStatus.text = if (ft.active) "פעיל: ${if (ft.kind == "staged") "תרחיש מבוים" else "יום רגיל"} · " +
            "${ft.windows} חלונות · ${ft.marks} סימונים" else "לא פעיל · ${ft.files().size} קבצים במכשיר"
    }

    /** copies the logs to cache/fieldtest and opens the share sheet: the participant chooses where they go */
    private fun exportField() {
        val files = HazardRuntime.fieldTest.files()
        if (files.isEmpty()) { fieldStatus.text = "אין קבצים לייצא"; return }
        val out = File(a.cacheDir, "fieldtest").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
        val uris = ArrayList(files.map { f ->
            FileProvider.getUriForFile(a, a.packageName + ".fieldtest", f.copyTo(File(out, f.name), overwrite = true))
        })
        val send = Intent(Intent.ACTION_SEND_MULTIPLE).setType("application/json")
            .putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        a.startActivity(Intent.createChooser(send, HazardSettingsText.FIELD_EXPORT))
    }

    private fun micGranted() = ContextCompat.checkSelfPermission(a, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    private fun setSwitchSilently(v: Boolean) {
        bgSwitch.setOnCheckedChangeListener(null)
        bgSwitch.isChecked = v
        bgSwitch.setOnCheckedChangeListener { _, x -> onBackgroundToggle(x) }
    }

    private fun onBackgroundToggle(on: Boolean) {
        if (!on) { save(prefs().copy(background = false), restartService = true); return }
        setSwitchSilently(false)                          // נדלק רק אחרי אישור + הרשאה
        AlertDialog.Builder(a).setTitle(HazardSettingsText.BACKGROUND).setMessage(HazardSettingsText.BACKGROUND_CONFIRM)
            .setPositiveButton(android.R.string.ok) { _, _ -> if (micGranted()) enableBackground() else requestMic() }
            .setNegativeButton(android.R.string.cancel, null).show()
    }

    /** תוצאת בקשת הרשאת המיקרופון */
    fun onMicResult(granted: Boolean) {
        if (granted) enableBackground() else { setSwitchSilently(false); status.text = HazardSettingsText.NO_MIC }
    }

    private fun enableBackground() {
        setSwitchSilently(true)
        save(prefs().copy(background = true), restartService = true)
    }

    /** מצב אמיתי מהשירות (פעיל / ממתין / חסום / מודל חסר) - לא "פעיל" כשבפועל לא */
    fun renderListen() {
        if (!::listen.isInitialized) return
        val p = prefs()
        val engine = HazardRuntime.engineReasonIfLoaded()
        listen.text = when {
            engine != null -> "⚠ $engine"
            !p.background -> HazardRuntime.STATUS_OFF
            !micGranted() -> HazardRuntime.STATUS_NO_PERMISSION
            HazardRuntime.listenStatus == HazardRuntime.STATUS_OFF -> "⏳ מפעיל את הזיהוי ברקע..."
            else -> HazardRuntime.listenStatus
        }
    }
}
