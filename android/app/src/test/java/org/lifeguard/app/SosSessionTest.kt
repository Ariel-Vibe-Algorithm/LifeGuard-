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
import org.lifeguard.app.core.PendingSos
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
