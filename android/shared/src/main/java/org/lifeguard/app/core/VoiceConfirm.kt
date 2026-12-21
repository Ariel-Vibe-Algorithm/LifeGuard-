package org.lifeguard.app.core

/**
 * A spoken answer to the "צריך/ה עזרה?" / "הכל בסדר?" question (on-device speech recognition only; nothing leaves
 * the phone). Voice can only ask for help - it never closes the question as "I'm OK" (a misheard word or someone
 * forcing the user must not cancel an emergency; "אני בסדר" stays a button, with the duress code if set).
 *   - always: a help word ("עזרה", "הצילו", "תעזרו", "help")
 *   - accident questions ("צריך/ה עזרה?"): also "כן" / "yes", unless the same phrase has "לא" / "no"
 */
object VoiceConfirm {
    private val HELP_STEMS = listOf("עזרה", "עזרו", "עזור", "תעזר", "הציל", "help")
    private val YES = setOf("כן", "yes", "yeah", "yep")
    private val NO = setOf("לא", "no", "nope")

    fun words(s: String): List<String> =
        s.lowercase().replace(Regex("[^\\p{L}\\p{N}\\s]"), " ").split(Regex("\\s+")).filter { it.isNotBlank() }
            .map { it.removePrefix("ו").takeIf { w -> w.isNotEmpty() } ?: it }     // "וכן" -> "כן"

    /** any of the recognizer's hypotheses asks for help */
    fun isHelp(hypotheses: List<String>, accident: Boolean): Boolean = hypotheses.any { h ->
        val w = words(h)
        w.any { x -> HELP_STEMS.any { x.startsWith(it) || x.endsWith(it) } } ||
            (accident && w.any { it in YES } && w.none { it in NO })
    }
}
