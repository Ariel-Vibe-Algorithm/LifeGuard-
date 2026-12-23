package org.lifeguard.app.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.core.content.ContextCompat
import org.lifeguard.app.core.VoiceConfirm

/**
 * Listens for a spoken "כן" / "עזרה" while "צריך/ה עזרה?" is open. On-device recognition only (Android 12+,
 * SpeechRecognizer.createOnDeviceSpeechRecognizer): no audio or text goes to any server. Not available -> null from
 * [create], and the screen keeps its buttons only. Main thread only.
 */
class VoiceAnswer private constructor(
    private val ctx: Context,
    private val accident: Boolean,
    private val onHelp: () -> Unit,
    private val onUnavailable: () -> Unit,
) {
    private val main = Handler(Looper.getMainLooper())
    private var sr: SpeechRecognizer? = null
    private var stopped = false

    fun start() {
        if (stopped || Build.VERSION.SDK_INT < 31) return
        val r = sr ?: SpeechRecognizer.createOnDeviceSpeechRecognizer(ctx).also { sr = it; it.setRecognitionListener(listener) }
        r.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "he-IL")
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5))
    }

    fun stop() {
        stopped = true
        main.removeCallbacksAndMessages(null)
        runCatching { sr?.cancel(); sr?.destroy() }
        sr = null
    }

    private fun check(b: Bundle?): Boolean {
        val h = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
        if (!stopped && VoiceConfirm.isHelp(h, accident)) { stop(); onHelp(); return true }
        return false
    }

    private fun again() { if (!stopped) main.postDelayed({ start() }, 250) }

    private val listener = object : RecognitionListener {
        override fun onResults(results: Bundle?) { if (!check(results)) again() }
        override fun onPartialResults(partialResults: Bundle?) { check(partialResults) }
        override fun onError(error: Int) {
            when (error) {
                SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE,
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> { stop(); onUnavailable() }
                else -> again()                    // silence / no match / busy: keep listening while the question is open
            }
        }
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}
    }

    companion object {
        /** null when on-device recognition or the microphone permission isn't available */
        fun create(ctx: Context, accident: Boolean, onHelp: () -> Unit, onUnavailable: () -> Unit): VoiceAnswer? {
            if (Build.VERSION.SDK_INT < 31) return null
            if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return null
            if (!SpeechRecognizer.isOnDeviceRecognitionAvailable(ctx)) return null
            return VoiceAnswer(ctx, accident, onHelp, onUnavailable)
        }
    }
}
