package org.lifeguard.app.ui

import android.app.Activity
import android.text.InputType
import android.widget.EditText
import android.widget.LinearLayout
import androidx.appcompat.app.AlertDialog
import org.lifeguard.app.LG
import org.lifeguard.app.core.DuressCodes

/** Settings: the duress code for "הכל בסדר?" (DuressCodes). Off until both codes are set. */
class DuressSettingsSection(private val a: Activity, private val box: LinearLayout) {
    private val status = Ui.text(a, "", 14f, bold = true, topDp = 0)
    private val setBtn = Ui.tonalButton(a, "") { openDialog() }
    private val clearBtn = Ui.button(a, "ביטול הקודים", outlined = true) { confirmClear() }

    fun build() {
        box.addView(status)
        box.addView(Ui.text(a, DuressCodes.EXPLAIN_HE, 13f, color = Ui.gray(a), topDp = 4))
        box.addView(setBtn)
        box.addView(clearBtn)
        render()
    }

    private fun render() {
        val on = LG.store.checkinCodes != null
        status.text = if (on) "קוד מצוקה: מופעל" else "קוד מצוקה: כבוי"
        setBtn.text = if (on) "שינוי הקודים" else "הגדרת קוד רגיל וקוד מצוקה"
        clearBtn.visibility = if (on) android.view.View.VISIBLE else android.view.View.GONE
    }

    private fun field(hint: String) = EditText(a).apply {
        this.hint = hint
        inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
        importantForAutofill = android.view.View.IMPORTANT_FOR_AUTOFILL_NO
    }

    private fun openDialog() {
        val ok = field("קוד רגיל (4-8 ספרות)")
        val duress = field("קוד מצוקה (שונה מהרגיל)")
        val again = field("קוד המצוקה שוב")
        val msg = Ui.text(a, "", 13f, color = Ui.gray(a))
        val col = LinearLayout(a).apply {
            orientation = LinearLayout.VERTICAL
            val p = Ui.dp(a, 20); setPadding(p, Ui.dp(a, 8), p, 0)
            addView(ok); addView(duress); addView(again); addView(msg)
        }
        val d = AlertDialog.Builder(a).setTitle("קוד מצוקה").setView(col)
            .setPositiveButton("שמירה", null).setNegativeButton("ביטול", null).create()
        d.setOnShowListener {
            d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val o = ok.text.toString(); val du = duress.text.toString()
                val err = DuressCodes.validate(o, du) ?: if (du != again.text.toString()) "קוד המצוקה לא זהה בשתי הפעמים" else null
                if (err != null) { msg.text = err; return@setOnClickListener }
                LG.store.checkinCodes = DuressCodes.make(o, du)
                render(); d.dismiss()
            }
        }
        d.show()
    }

    private fun confirmClear() {
        AlertDialog.Builder(a).setTitle("לבטל את קוד המצוקה?")
            .setMessage("\"אני בסדר\" יחזור להיות לחיצה אחת, בלי קוד.")
            .setPositiveButton("ביטול הקודים") { _, _ -> LG.store.checkinCodes = null; render() }
            .setNegativeButton("השארה", null).show()
    }
}
