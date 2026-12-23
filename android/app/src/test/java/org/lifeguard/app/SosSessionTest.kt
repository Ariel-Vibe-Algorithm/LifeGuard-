package org.lifeguard.app

import android.app.Application
import android.app.NotificationManager
import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okhttp3.mockwebserver.SocketPolicy
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.lifeguard.app.alert.AlarmPlayer
import org.lifeguard.app.api.ApiException
import org.lifeguard.app.core.NoSignalPolicy
import org.lifeguard.app.core.PendingSos
import org.lifeguard.app.core.SmsState
import org.lifeguard.app.service.IncidentManager
import org.lifeguard.app.service.SmsGateway
import org.lifeguard.app.service.SmsSender
import org.lifeguard.app.store.SecureStore
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.security.Key
import java.security.KeyStoreSpi
import java.security.Provider
import java.security.Security
import java.util.Collections
import java.util.Date
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.crypto.spec.SecretKeySpec
import kotlin.concurrent.thread

/**
 * SOS against a login that is lost (401), and "I'm safe" while the SOS is on its way to the server.
 * The real IncidentManager, SecureStore and ApiClient run here; the server, the SMS and Android's storage are fakes.
 */
class SosSessionTest {
    private val server = MockWebServer()
    private val fake = FakeServer()
    private val sms = FakeSms()
    private lateinit var app: FakeApp
    private val store get() = LG.store

    @Before fun setUp() {
        if (Security.getProvider(FakeKeystore.NAME) == null) Security.addProvider(FakeKeystore())
        server.dispatcher = fake
        server.start()
        androidVersion(28)                      // the stubs say 0, and androidx then takes a path for Android 4
        app = FakeApp()
        setLg("app", app)
        setLg("store", SecureStore(app))
        setLg("alarm", bare(AlarmPlayer::class.java))
        IncidentManager.sms = sms
        IncidentManager.networkUp = { true }
        store.serverUrl = server.url("/").toString()
        store.beginSession("token-dana", "dana", "Dana")
        store.emergencyNumbers = listOf("0500000000")
    }

    @After fun tearDown() {
        IncidentManager.sms = SmsSender
        IncidentManager.networkUp = { LG.networkAvailable(it) }
        androidVersion(0)
        server.shutdown()
        app.dir.deleteRecursively()
    }

    private fun queueSos(id: String = "sos-1") { store.pendingSos = PendingSos(id, "loud", LG.nowSec(), null) }

    /** What LifeGuardService.onAuthLost and MainActivity do on a 401. */
    private fun loseSession() {
        IncidentManager.onSessionLost(app)
        store.clearSession(keepPendingSos = true)
    }

    // ---------------------------------------------------------------- the login is lost
    @Test fun lost_login_sends_the_sms_at_once_and_the_sos_goes_out_after_login() {
        queueSos()
        fake.unauthorized = true
        IncidentManager.processOutbox(app)
        assertEquals("the network works and it's the first try: no SMS yet", 0, sms.sent.size)

        loseSession()
        assertEquals(1, sms.sent.size)
        assertTrue(sms.sent[0], "Dana needs help" in sms.sent[0])
        assertEquals("sos-1", store.pendingSos?.clientId)
        loseSession()                                    // the open screen gets the same 401
        assertEquals("one SMS, not two", 1, sms.sent.size)

        fake.unauthorized = false
        store.beginSession("token-dana-2", "dana", "Dana")
        store.pendingSos = store.pendingSos?.copy(lastAttemptAt = 0.0)      // don't wait for the retry delay
        IncidentManager.processOutbox(app)
        assertEquals(mapOf("sos-1" to "active"), fake.statuses())
        assertEquals("inc-sos-1", store.activeIncidentId)
        assertNull(store.pendingSos)
        assertEquals(1, sms.sent.size)
    }

    @Test fun another_account_never_sends_the_previous_users_sos() {
        queueSos()
        fake.unauthorized = true
        IncidentManager.processOutbox(app)
        loseSession(); loseSession()
        fake.unauthorized = false
        store.beginSession("token-noa", "noa", "Noa")
        assertNull(store.pendingSos)
        IncidentManager.processOutbox(app)
        IncidentManager.processPendingResolve()
        assertTrue(fake.statuses().isEmpty())
        assertEquals("noa", store.username)
    }

    @Test fun an_ordinary_logout_still_deletes_the_queue() {
        queueSos()
        store.clearSession()
        assertNull(store.pendingSos)
        store.beginSession("token-dana-2", "dana", "Dana")
        assertNull(store.pendingSos)
    }

    @Test fun an_unreadable_token_is_not_a_lost_login() {
        queueSos()
        store.token = null
        val e = runCatching { LG.api().inbox() }.exceptionOrNull() as ApiException
        assertFalse(e.isAuth)
        assertTrue(e.isRetryable)
        IncidentManager.processOutbox(app)
        assertEquals("kept for another try", 1, store.pendingSos?.attempts)
        assertEquals("dana", store.username)
    }

    // ---------------------------------------------------------------- "I'm safe" at the moment of sending
    @Test fun safe_while_the_request_is_in_flight_closes_the_incident() {
        queueSos()
        cancelInFlight(falseAlarm = false)
        assertEquals(mapOf("sos-1" to "resolved"), fake.statuses())
        assertFalse(IncidentManager.isActive)
        assertNull(store.pendingResolveId)
    }

    @Test fun false_alarm_while_the_request_is_in_flight_is_sent_as_a_false_alarm() {
        queueSos()
        cancelInFlight(falseAlarm = true)
        assertEquals(mapOf("sos-1" to "cancelled"), fake.statuses())
    }

    @Test fun safe_in_flight_and_the_answer_is_lost_still_closes_the_incident() {
        queueSos()
        fake.dropCreateAnswer = true
        cancelInFlight(falseAlarm = false)
        assertEquals("opened on the server, the phone doesn't know", mapOf("sos-1" to "active"), fake.statuses())
        assertNotNull(store.pendingResolveId)
        fake.dropCreateAnswer = false
        IncidentManager.processPendingResolve()
        assertEquals(mapOf("sos-1" to "resolved"), fake.statuses())
        assertNull(store.pendingResolveId)
    }

    @Test fun a_waiting_close_survives_a_lost_login_of_the_same_account_only() {
        for ((user, expected) in listOf("dana" to "cancelled", "noa" to "active")) {
            fake.incidents.clear()
            store.beginSession("t", "dana", "Dana")
            queueSos()
            IncidentManager.processOutbox(app)
            assertEquals("inc-sos-1", store.activeIncidentId)
            fake.unauthorized = true
            IncidentManager.resolve(app, falseAlarm = true)
            IncidentManager.processPendingResolve()
            loseSession(); loseSession()
            fake.unauthorized = false
            store.beginSession("t2", user, user)
            IncidentManager.processPendingResolve()
            assertEquals(user, mapOf("sos-1" to expected), fake.statuses())
        }
    }

    // ---------------------------------------------------------------- an old SOS after login: ask first
    /** An SOS queued [minutesAgo], one failed send, then the login is lost and the same account logs in again. */
    private fun oldSosAfterLogin(minutesAgo: Int, reachedServer: String? = null, mode: String = "loud") {
        store.localSiren = false
        store.pendingSos = PendingSos("sos-1", mode, LG.nowSec() - minutesAgo * 60, null, attempts = 1)
        if (reachedServer != null) fake.incidents["sos-1"] = reachedServer
        loseSession()
        smsResult(SmsState.SENT, secondsAgo = 60)
        store.beginSession("token-dana-2", "dana", "Dana")
    }

    @Test fun a_recent_sos_is_sent_after_login_without_asking() {
        oldSosAfterLogin(29)
        assertNull(IncidentManager.heldSos)
        assertTrue(IncidentManager.isActive)
        IncidentManager.processOutbox(app)
        assertEquals(mapOf("sos-1" to "active"), fake.statuses())
    }

    @Test fun an_old_sos_waits_for_an_answer_and_blocks_nothing() {
        oldSosAfterLogin(31)
        val smsBefore = sms.sent.size
        assertEquals("sos-1", IncidentManager.heldSos?.clientId)
        assertFalse("not an active emergency: no recording, a new SOS isn't blocked", IncidentManager.isActive)
        IncidentManager.networkUp = { false }
        repeat(3) { IncidentManager.processOutbox(app) }
        assertTrue(fake.statuses().isEmpty())
        assertEquals(smsBefore, sms.sent.size)
    }

    @Test fun an_old_sos_without_a_lost_login_is_still_sent_by_itself() {
        store.pendingSos = PendingSos("sos-1", "loud", LG.nowSec() - 5 * 3600, null, attempts = 40)
        IncidentManager.processOutbox(app)
        assertEquals(mapOf("sos-1" to "active"), fake.statuses())
    }

    @Test fun yes_sends_the_old_sos_now() {
        oldSosAfterLogin(300)
        IncidentManager.startSos(app, "loud", source = "late_confirm")
        assertTrue(IncidentManager.isActive)
        IncidentManager.processOutbox(app)
        assertEquals(mapOf("sos-1" to "active"), fake.statuses())
        assertEquals("inc-sos-1", store.activeIncidentId)
        assertTrue("the first SMS is remembered, so 'I'm safe' reaches the contacts too", store.sosSmsSent)
    }

    @Test fun yes_opens_a_new_incident_when_the_old_one_was_already_closed() {
        oldSosAfterLogin(300, reachedServer = "resolved")
        IncidentManager.startSos(app, "loud", source = "late_confirm")
        repeat(2) { IncidentManager.processOutbox(app) }
        assertEquals(2, fake.statuses().size)
        val opened = fake.statuses().filterValues { it == "active" }.keys.single()
        assertEquals("inc-$opened", store.activeIncidentId)
        assertNull(store.pendingSos)
    }

    @Test fun yes_joins_the_old_incident_when_it_is_still_open_and_silent_stays_silent() {
        oldSosAfterLogin(300, reachedServer = "active")
        IncidentManager.startSos(app, "silent", source = "shake")
        IncidentManager.processOutbox(app)
        assertEquals(mapOf("sos-1" to "active"), fake.statuses())
        assertEquals("silent", IncidentManager.activeMode)
    }

    @Test fun no_never_rings_the_contacts_and_closes_only_what_was_opened() {
        for (reached in listOf(null, "active")) {
            fake.incidents.clear(); fake.creates = 0
            oldSosAfterLogin(300, reachedServer = reached)
            IncidentManager.resolve(app)
            IncidentManager.processPendingResolve()
            assertEquals(0, fake.creates)
            assertEquals(if (reached == null) emptyMap() else mapOf("sos-1" to "resolved"), fake.statuses())
            assertNull(store.pendingSos)
            assertNull(store.pendingResolveId)
        }
        assertTrue(sms.sent.last(), "Dana is safe now" in sms.sent.last())
    }

    // ---------------------------------------------------------------- the SMS after a lost login
    @Test fun a_failed_sms_is_sent_again_every_minute_without_a_login() {
        queueSos()
        loseSession()
        assertEquals(1, sms.sent.size)
        smsResult(SmsState.FAILED, secondsAgo = 10)
        assertTrue(IncidentManager.retrySmsWithoutLogin(app))
        assertEquals("a minute hasn't passed", 1, sms.sent.size)
        smsResult(SmsState.FAILED, secondsAgo = 61, attempts = 7)       // more than the 5 tries of an ordinary SOS
        assertTrue(IncidentManager.retrySmsWithoutLogin(app))
        assertEquals(2, sms.sent.size)
        assertTrue("the name is still known: " + sms.sent[1], "Dana needs help" in sms.sent[1])
        assertTrue("waiting for the result", IncidentManager.retrySmsWithoutLogin(app))
        smsResult(SmsState.SENT, secondsAgo = 1)
        assertFalse("sent: the service can stop", IncidentManager.retrySmsWithoutLogin(app))
        assertEquals(2, sms.sent.size)
    }

    @Test fun the_sms_retries_end() {
        queueSos()
        loseSession()
        smsResult(SmsState.FAILED, secondsAgo = 61, attempts = NoSignalPolicy.SMS_MAX_ATTEMPTS_NO_LOGIN)
        assertFalse("out of tries", IncidentManager.retrySmsWithoutLogin(app))
        smsResult(SmsState.FAILED, secondsAgo = 3600, attempts = 1)
        assertFalse("the phone was off for an hour: no late SMS", IncidentManager.retrySmsWithoutLogin(app))
        smsResult(SmsState.SENDING, secondsAgo = 300)
        assertFalse("no result ever came", IncidentManager.retrySmsWithoutLogin(app))
        store.pendingSos = null
        assertFalse("nothing queued", IncidentManager.retrySmsWithoutLogin(app))
        assertEquals(1, sms.sent.size)
    }

    private fun smsResult(state: SmsState, secondsAgo: Int, attempts: Int = 1) {
        store.pendingSos = store.pendingSos!!.copy(smsState = state, smsAttempts = attempts, lastSmsAt = LG.nowSec() - secondsAgo)
    }

    // ---------------------------------------------------------------- an incident that is already on the server
    @Test fun an_active_incident_can_be_closed_after_login() {
        queueSos()
        IncidentManager.processOutbox(app)
        fake.unauthorized = true
        loseSession(); loseSession()
        fake.unauthorized = false
        store.beginSession("token-dana-2", "dana", "Dana")
        assertEquals("inc-sos-1", store.activeIncidentId)
        assertEquals("loud", IncidentManager.activeMode)
        IncidentManager.verifyActive()
        assertTrue(IncidentManager.isActive)
        IncidentManager.resolve(app)
        IncidentManager.processPendingResolve()
        assertEquals(mapOf("sos-1" to "resolved"), fake.statuses())
    }

    @Test fun an_active_incident_that_was_closed_meanwhile_is_dropped_after_login() {
        queueSos()
        IncidentManager.processOutbox(app)
        loseSession()
        fake.incidents["sos-1"] = "resolved"
        store.beginSession("token-dana-2", "dana", "Dana")
        IncidentManager.verifyActive()
        assertFalse(IncidentManager.isActive)
    }

    @Test fun an_active_incident_is_not_kept_for_another_account_or_an_ordinary_logout() {
        queueSos()
        IncidentManager.processOutbox(app)
        loseSession()
        store.beginSession("token-noa", "noa", "Noa")
        assertNull(store.activeIncidentId)
        store.activeIncidentId = "inc-noa"
        store.clearSession()
        assertNull(store.activeIncidentId)
        assertEquals("", store.ownerName)
    }

    private fun cancelInFlight(falseAlarm: Boolean) {
        fake.createArrived = CountDownLatch(1)
        fake.answerCreate = CountDownLatch(1)
        val sending = thread { IncidentManager.processOutbox(app) }
        assertTrue(fake.createArrived!!.await(10, TimeUnit.SECONDS))
        IncidentManager.resolve(app, falseAlarm)
        fake.answerCreate!!.countDown()
        sending.join(10_000)
        assertFalse(sending.isAlive)
        fake.createArrived = null; fake.answerCreate = null
    }

    // ---------------------------------------------------------------- fakes
    /** Like the real server: the same client_id returns the same incident. */
    private class FakeServer : Dispatcher() {
        val incidents: MutableMap<String, String> = Collections.synchronizedMap(LinkedHashMap())
        @Volatile var creates = 0
        @Volatile var unauthorized = false
        @Volatile var dropCreateAnswer = false
        @Volatile var createArrived: CountDownLatch? = null
        @Volatile var answerCreate: CountDownLatch? = null

        fun statuses() = incidents.toMap()

        override fun dispatch(request: RecordedRequest): MockResponse {
            if (unauthorized) return json(401, JSONObject().put("error", "unauthorized").put("message", "x"))
            val path = request.path.orEmpty().substringBefore('?')
            if (request.method == "POST" && path.endsWith("/incidents")) {
                val cid = JSONObject(request.body.readUtf8()).getString("client_id")
                creates++
                incidents.putIfAbsent(cid, "active")
                createArrived?.countDown()
                answerCreate?.await(10, TimeUnit.SECONDS)
                if (dropCreateAnswer) return MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)
                return incident(cid)
            }
            if (request.method == "PATCH") {
                val cid = path.substringAfterLast("/inc-")
                incidents[cid] = JSONObject(request.body.readUtf8()).getString("status")
                return incident(cid)
            }
            if (request.method == "GET") {
                val cid = path.substringAfterLast(if ("/by-client/" in path) "/by-client/" else "/inc-")
                if (cid in incidents) return incident(cid)
            }
            return json(404, JSONObject().put("error", "not_found").put("message", path))
        }

        private fun incident(cid: String) = json(200, JSONObject().put("id", "inc-$cid").put("mode", "loud")
            .put("status", incidents[cid]).put("activation", "full"))

        private fun json(code: Int, o: JSONObject) =
            MockResponse().setResponseCode(code).setHeader("Content-Type", "application/json").setBody(o.toString())
    }

    private class FakeSms : SmsGateway {
        val sent = CopyOnWriteArrayList<String>()
        override fun hasPermission(ctx: Context) = true
        override fun send(ctx: Context, numbers: List<String>, text: String, kind: String): Int { sent += text; return numbers.size }
    }

    private class FakeApp : Application() {
        val dir: File = kotlin.io.path.createTempDirectory("lifeguard-sos").toFile()
        private val prefs = HashMap<String, SharedPreferences>()
        override fun getApplicationContext(): Context = this
        override fun getNoBackupFilesDir(): File = dir
        override fun getFilesDir(): File = dir
        override fun getPackageName() = "org.lifeguard.app"
        /** No permissions, so a new SOS doesn't wait for GPS. */
        override fun checkPermission(p: String, pid: Int, uid: Int) = android.content.pm.PackageManager.PERMISSION_DENIED
        override fun getSharedPreferences(name: String?, mode: Int) = prefs.getOrPut(name.orEmpty()) { MemoryPrefs() }
        override fun getSystemService(name: String): Any? =
            if (name == Context.NOTIFICATION_SERVICE) bare(NotificationManager::class.java) else null
    }

    private class MemoryPrefs : SharedPreferences {
        private val m = HashMap<String, Any?>()
        private fun <T> read(f: (Map<String, Any?>) -> T): T = synchronized(m) { f(m) }
        override fun getAll(): MutableMap<String, *> = read { HashMap(it) }
        override fun getString(k: String, d: String?) = read { it[k] as String? ?: d }
        @Suppress("UNCHECKED_CAST")
        override fun getStringSet(k: String, d: MutableSet<String>?) = read { it[k] as MutableSet<String>? ?: d }
        override fun getInt(k: String, d: Int) = read { it[k] as Int? ?: d }
        override fun getLong(k: String, d: Long) = read { it[k] as Long? ?: d }
        override fun getFloat(k: String, d: Float) = read { it[k] as Float? ?: d }
        override fun getBoolean(k: String, d: Boolean) = read { it[k] as Boolean? ?: d }
        override fun contains(k: String) = read { k in it }
        override fun registerOnSharedPreferenceChangeListener(l: SharedPreferences.OnSharedPreferenceChangeListener?) {}
        override fun unregisterOnSharedPreferenceChangeListener(l: SharedPreferences.OnSharedPreferenceChangeListener?) {}
        override fun edit() = object : SharedPreferences.Editor {
            private val ops = ArrayList<() -> Unit>()
            private fun put(k: String, v: Any?) = apply { ops += { if (v == null) m.remove(k) else m[k] = v } }
            override fun putString(k: String, v: String?) = put(k, v)
            override fun putStringSet(k: String, v: MutableSet<String>?) = put(k, v)
            override fun putInt(k: String, v: Int) = put(k, v)
            override fun putLong(k: String, v: Long) = put(k, v)
            override fun putFloat(k: String, v: Float) = put(k, v)
            override fun putBoolean(k: String, v: Boolean) = put(k, v)
            override fun remove(k: String) = put(k, null)
            override fun clear() = apply { ops += { m.clear() } }
            override fun commit(): Boolean { synchronized(m) { ops.forEach { it() } }; return true }
            override fun apply() { commit() }
        }
    }

    /** An "AndroidKeyStore" with one ready AES key. */
    class FakeKeystore : Provider(NAME, 1.0, "test") {
        init { put("KeyStore.$NAME", Spi::class.java.name) }
        companion object { const val NAME = "AndroidKeyStore" }

        class Spi : KeyStoreSpi() {
            override fun engineGetKey(alias: String?, password: CharArray?): Key = SecretKeySpec(ByteArray(32) { 7 }, "AES")
            override fun engineLoad(stream: InputStream?, password: CharArray?) {}
            override fun engineGetCertificateChain(alias: String?) = null
            override fun engineGetCertificate(alias: String?) = null
            override fun engineGetCreationDate(alias: String?) = Date(0)
            override fun engineSetKeyEntry(a: String?, k: Key?, p: CharArray?, c: Array<out java.security.cert.Certificate>?) {}
            override fun engineSetKeyEntry(a: String?, k: ByteArray?, c: Array<out java.security.cert.Certificate>?) {}
            override fun engineSetCertificateEntry(a: String?, c: java.security.cert.Certificate?) {}
            override fun engineDeleteEntry(alias: String?) {}
            override fun engineAliases() = Collections.enumeration(listOf<String>())
            override fun engineContainsAlias(alias: String?) = true
            override fun engineSize() = 1
            override fun engineIsKeyEntry(alias: String?) = true
            override fun engineIsCertificateEntry(alias: String?) = false
            override fun engineGetCertificateAlias(c: java.security.cert.Certificate?) = null
            override fun engineStore(stream: OutputStream?, password: CharArray?) {}
        }
    }

    companion object {
        private fun setLg(name: String, value: Any) =
            LG::class.java.getDeclaredField(name).apply { isAccessible = true }.set(LG, value)

        private val unsafeClass = Class.forName("sun.misc.Unsafe")      // not in android.jar, so by reflection
        private val unsafe = unsafeClass.getDeclaredField("theUnsafe").apply { isAccessible = true }.get(null)

        /** An instance without running its constructor (the Android stubs can't run it). */
        private fun <C> bare(c: Class<C>): C =
            c.cast(unsafeClass.getMethod("allocateInstance", Class::class.java).invoke(unsafe, c))!!

        private fun androidVersion(v: Int) {
            val f = Build.VERSION::class.java.getField("SDK_INT")
            val field = java.lang.reflect.Field::class.java
            val base = unsafeClass.getMethod("staticFieldBase", field).invoke(unsafe, f)
            val offset = unsafeClass.getMethod("staticFieldOffset", field).invoke(unsafe, f)
            unsafeClass.getMethod("putInt", Any::class.java, Long::class.javaPrimitiveType, Int::class.javaPrimitiveType)
                .invoke(unsafe, base, offset, v)
        }
    }
}
