package org.lifeguard.app.ui

import android.app.Activity
import android.view.View
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import com.google.android.material.materialswitch.MaterialSwitch
import org.lifeguard.app.LG
import org.lifeguard.app.core.ShakeDetector
import org.lifeguard.app.service.LifeGuardService

/** Settings: shake-to-SOS (off / silent / loud) and answering "צריך/ה עזרה?" by voice. */
class QuickSosSettingsSection(private val a: Activity, private val box: LinearLayout) {
    fun build() {
        box.addView(Ui.text(a, "ניעור הטלפון", 15f, bold = true, topDp = 0))
        box.addView(RadioGroup(a).apply {
            orientation = RadioGroup.VERTICAL
            for ((key, label) in ShakeDetector.MODES_HE) {
                val rb = RadioButton(a).apply { id = View.generateViewId(); tag = key; text = label; textSize = 15f }
                addView(rb)
                if (key == LG.store.shakeMode) check(rb.id)
            }
            setOnCheckedChangeListener { g, id ->
                (g.findViewById<RadioButton>(id)?.tag as? String)?.let { LG.store.shakeMode = it; LifeGuardService.start(a) }
            }
        })
        box.addView(Ui.text(a, ShakeDetector.EXPLAIN_HE, 13f, color = Ui.gray(a), topDp = 0))
        box.addView(View(a).apply {
            setBackgroundColor(Ui.color(a, org.lifeguard.app.R.color.lg_separator))
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Ui.dp(a, 1)).apply { topMargin = Ui.dp(a, 8) }
        })
        box.addView(MaterialSwitch(a).apply {
            text = "אישור קולי: לענות \"כן\" או \"עזרה\" כשהטלפון שואל אם צריך עזרה"
            isChecked = LG.store.voiceConfirm
            setOnCheckedChangeListener { _, v -> LG.store.voiceConfirm = v }
        })
        box.addView(Ui.text(a, VOICE_EXPLAIN, 13f, color = Ui.gray(a), topDp = 0))
    }

    companion object {
        const val VOICE_EXPLAIN = "אחרי נפילה או תאונה הטלפון שואל \"צריך/ה עזרה?\". אפשר לענות בלחיצה, או לומר \"כן\" " +
            "או \"עזרה\", והקריאה נשלחת מיד למתנדבים ולאנשי הקשר. הזיהוי הקולי נעשה רק בטלפון (אנדרואיד 12 ומעלה " +
            "עם זיהוי דיבור במכשיר); שום דבר לא מוקלט ולא נשלח. בקול אפשר רק לבקש עזרה, לא לבטל: \"אני בסדר\" רק בלחיצה."
    }
}
