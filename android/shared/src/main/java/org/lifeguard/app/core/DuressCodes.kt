package org.lifeguard.app.core

import org.json.JSONObject
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

/**
 * Duress code for "הכל בסדר?" (optional, off until the user sets both codes).
 * With codes set, "אני בסדר" asks for a code:
 *   - the regular code  -> the screen closes, nothing else happens;
 *   - the duress code   -> the screen closes exactly the same way, and a silent SOS goes out (someone may be forcing
 *                          the user to answer "I'm OK");
 *   - a wrong code      -> "קוד שגוי"; the countdown keeps running, so no correct code = SOS as if there was no answer.
 * Only salted PBKDF2 hashes are kept (encrypted again by SecureStore). Pure JVM, so it is unit-tested.
 */
object DuressCodes {
    enum class Verdict { OK, DURESS, WRONG }

    const val MIN_LEN = 4
    const val MAX_LEN = 8
    private const val ITER = 20_000

    /** Hebrew error, or null when the pair is valid. */
    fun validate(ok: String, duress: String): String? = when {
        !ok.all(Char::isDigit) || !duress.all(Char::isDigit) -> "רק ספרות"
        ok.length !in MIN_LEN..MAX_LEN || duress.length !in MIN_LEN..MAX_LEN -> "כל קוד: $MIN_LEN עד $MAX_LEN ספרות"
        ok == duress -> "קוד המצוקה חייב להיות שונה מהקוד הרגיל"
        ok.toSet().size == 1 || duress.toSet().size == 1 -> "קוד עם ספרה אחת שחוזרת קל לנחש"
        else -> null
    }

    /** JSON to store (both codes hashed with their own salt). Throws on an invalid pair. */
    fun make(ok: String, duress: String, random: SecureRandom = SecureRandom()): String {
        validate(ok, duress)?.let { throw IllegalArgumentException(it) }
        return JSONObject().put("v", 1).put("ok", entry(ok, random)).put("duress", entry(duress, random)).toString()
    }

    fun check(stored: String, entered: String): Verdict {
        val j = JSONObject(stored)
        return when {
            matches(j.getString("duress"), entered) -> Verdict.DURESS     // checked first; both always computed below
            matches(j.getString("ok"), entered) -> Verdict.OK
            else -> Verdict.WRONG
        }
    }

    private fun entry(pin: String, random: SecureRandom): String {
        val salt = ByteArray(16).also(random::nextBytes)
        return hex(salt) + ":" + hex(hash(pin, salt))
    }

    private fun matches(entry: String, pin: String): Boolean {
        val (s, h) = entry.split(":")
        return MessageDigest.isEqual(hash(pin, unhex(s)), unhex(h))
    }

    private fun hash(pin: String, salt: ByteArray): ByteArray =
        SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
            .generateSecret(PBEKeySpec(pin.toCharArray(), salt, ITER, 256)).encoded

    private fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it) }
    private fun unhex(s: String) = ByteArray(s.length / 2) { s.substring(2 * it, 2 * it + 2).toInt(16).toByte() }

    const val EXPLAIN_HE = "אם מישהו מכריח אותך לענות \"אני בסדר\", מקלידים את קוד המצוקה במקום הקוד הרגיל. " +
        "המסך נסגר בדיוק כמו תמיד, ובשקט נשלחת קריאה לעזרה עם המיקום שלך. " +
        "כשהקודים מוגדרים, \"אני בסדר\" מבקש קוד. אם שכחת את הקוד והזמן נגמר, נשלחת קריאה לעזרה כאילו לא ענית. " +
        "הקודים נשמרים רק בטלפון, מוצפנים."
}
