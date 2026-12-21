package org.lifeguard.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test
import org.lifeguard.app.core.DuressCodes
import org.lifeguard.app.core.DuressCodes.Verdict

class DuressCodesTest {
    @Test fun regular_duress_and_wrong_codes() {
        val s = DuressCodes.make("2580", "1397")
        assertEquals(Verdict.OK, DuressCodes.check(s, "2580"))
        assertEquals(Verdict.DURESS, DuressCodes.check(s, "1397"))
        for (w in listOf("", "258", "25800", "0000", "1396", "abcd")) assertEquals(w, Verdict.WRONG, DuressCodes.check(s, w))
    }

    @Test fun only_salted_hashes_are_stored() {
        val a = DuressCodes.make("2580", "1397"); val b = DuressCodes.make("2580", "1397")
        assertFalse(a.contains("2580") || a.contains("1397"))
        assertFalse(JSONObject(a).getString("ok") == JSONObject(b).getString("ok"))     // a new salt each time
    }

    @Test fun validation() {
        assertNull(DuressCodes.validate("2580", "139713"))
        assertNotNull(DuressCodes.validate("2580", "2580"))         // must differ
        assertNotNull(DuressCodes.validate("258", "1397"))          // too short
        assertNotNull(DuressCodes.validate("2580", "123456789"))    // too long
        assertNotNull(DuressCodes.validate("25a0", "1397"))         // digits only
        assertNotNull(DuressCodes.validate("1111", "1397"))         // one repeated digit
    }

    @Test(expected = IllegalArgumentException::class) fun make_rejects_invalid() { DuressCodes.make("1234", "1234") }
}
