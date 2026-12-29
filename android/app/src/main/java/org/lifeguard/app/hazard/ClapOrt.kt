package org.lifeguard.app.hazard

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import java.io.File
import java.nio.FloatBuffer
import java.security.MessageDigest

/**
 * The CLAP audio encoder (models/clap_audio.onnx, Apache-2.0, 59 MB) run by onnxruntime-android on the device, one
 * thread (like the desktop app). The asset is copied once to noBackupFilesDir so onnxruntime can open it from a file;
 * the copy is checked against the sha256 in clap_head.json. Nothing leaves the device.
 */
class ClapOrtEncoder private constructor(private val env: OrtEnvironment, private val session: OrtSession,
                                         private val inputName: String) : ClapEncoder, AutoCloseable {
    override fun embed(features: FloatArray): FloatArray {
        OnnxTensor.createTensor(env, FloatBuffer.wrap(features), longArrayOf(1, 1, ClapHead.FRAMES.toLong(), 64)).use { t ->
            session.run(mapOf(inputName to t)).use { res ->
                val out = (res.get(0) as OnnxTensor).floatBuffer
                return FloatArray(out.remaining()).also { out.get(it) }
            }
        }
    }

    override fun close() = session.close()

    companion object {
        const val HEAD_JSON = "hazard/clap_head.json"
        const val HEAD_BIN = "hazard/clap_head.bin"

        /** null + reason when the model isn't in this build (the app then keeps its YAMNet-only detection). */
        fun load(ctx: Context): Pair<ClapSoundDanger?, String?> = try {
            val head = ClapHead(ctx.assets.open(HEAD_JSON).use { String(it.readBytes(), Charsets.UTF_8) },
                ctx.assets.open(HEAD_BIN).use { it.readBytes() })
            val file = File(ctx.noBackupFilesDir, "hazard/${head.onnxAsset}")
            if (!file.isFile || sha256(file) != head.onnxSha256) {
                file.parentFile?.mkdirs()
                val tmp = File(file.path + ".part")
                ctx.assets.open("hazard/${head.onnxAsset}").use { i -> tmp.outputStream().use { i.copyTo(it, 1 shl 20) } }
                check(sha256(tmp) == head.onnxSha256) { "model file damaged" }
                check(tmp.renameTo(file) || (file.delete() && tmp.renameTo(file))) { "rename" }
            }
            val env = OrtEnvironment.getEnvironment()
            val opts = OrtSession.SessionOptions().apply { setIntraOpNumThreads(1); setInterOpNumThreads(1) }
            val enc = ClapOrtEncoder(env, env.createSession(file.path, opts), head.inputName)
            ClapSoundDanger(head, enc) to null
        } catch (e: java.io.FileNotFoundException) {
            null to "מודל הקול CLAP לא נכלל בגרסה הזו - משתמשים בזיהוי הקולי הקודם"
        } catch (e: Throwable) {
            null to "מודל הקול CLAP לא נטען (${e.javaClass.simpleName}) - משתמשים בזיהוי הקולי הקודם"
        }

        private fun sha256(f: File): String {
            val md = MessageDigest.getInstance("SHA-256")
            f.inputStream().use { i -> val buf = ByteArray(1 shl 20); while (true) { val n = i.read(buf); if (n < 0) break; md.update(buf, 0, n) } }
            return md.digest().joinToString("") { "%02x".format(it) }
        }
    }
}
