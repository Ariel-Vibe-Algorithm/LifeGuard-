# -*- coding: utf-8 -*-
"""
phrase_stream.py - the microphone phrase while it is still being spoken.

Why: SpeechRecognition hands over a phrase only after it ended (0.8 s of quiet, or the 4 s limit), so a scream that
lasts was analysed only seconds after it began. Here the same phrase is cut by the same rules, but every full 1.5 s
window goes to the sound models the moment it is recorded, and the local speech recognition decodes while the person
speaks.

What does not change: the phrase boundaries, the audio of each window and the thresholds. `capture` mirrors
speech_recognition.Recognizer.listen (3.17) and returns the same bytes, and a live window holds exactly the samples the
finished phrase gives for that window (tests/test_phrase_stream.py). So the models give the same scores, only earlier.
Audio stays in memory and is dropped with the phrase.
"""
import collections
import itertools
import math
import threading

import numpy as np

try:
    import audioop
except ImportError:                      # Python 3.13+: SpeechRecognition installs audioop-lts under the same name
    audioop = None

RATE = 16000
WINDOW_S = 1.5                           # hazard_monitor.WINDOW_S
_IDS = itertools.count(1)


class LivePhrase:
    """One phrase: 16 kHz samples that are certain to be in the finished phrase, handed out as they arrive."""

    def __init__(self, rate, width, on_window=None, on_samples=None):
        self.id = next(_IDS)
        self.rate, self.width = rate, width
        self.on_window = on_window or (lambda phrase, x: None)
        self.on_samples = on_samples or (lambda phrase, x: None)
        self.windows = 0                 # windows already handed out
        self.samples = 0                 # samples already handed out to on_samples
        self._state = None
        self._held = b""
        self._tail = np.zeros(0, np.float32)
        self._n = int(WINDOW_S * RATE)

    def add(self, buffer, keep):
        """keep=False: quiet that may still be cut from the end of the phrase, so it waits."""
        self._held += buffer
        if not keep:
            return
        raw, self._held = self._held, b""
        if self.width != 2:
            raw = audioop.lin2lin(raw, self.width, 2)
        if self.rate != RATE:
            raw, self._state = audioop.ratecv(raw, 2, 1, self.rate, RATE, self._state)
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        self.samples += len(x)
        self.on_samples(self, x)
        self._tail = np.concatenate([self._tail, x])
        while len(self._tail) >= self._n:
            self.windows += 1
            self.on_window(self, self._tail[:self._n])
            self._tail = self._tail[self._n:]


def capture(rec, source, timeout=None, phrase_time_limit=None, begin=None):
    """
    Recognizer.listen(source, timeout, phrase_time_limit) with a live view: begin() -> an object with add(buffer, keep)
    (LivePhrase) for each phrase attempt. Returns (AudioData, that object). A sound shorter than phrase_threshold is
    dropped as in listen, and the next one begins a new object.
    """
    import speech_recognition as sr
    sec = float(source.CHUNK) / source.SAMPLE_RATE
    pause_n = int(math.ceil(rec.pause_threshold / sec))
    phrase_n = int(math.ceil(rec.phrase_threshold / sec))
    quiet_n = int(math.ceil(rec.non_speaking_duration / sec))

    def adjust(energy):
        if rec.dynamic_energy_threshold:
            damping = rec.dynamic_energy_adjustment_damping ** sec
            rec.energy_threshold = rec.energy_threshold * damping + energy * rec.dynamic_energy_ratio * (1 - damping)

    elapsed = 0.0
    while True:
        frames = collections.deque()
        while True:                                          # wait for sound
            elapsed += sec
            if timeout and elapsed > timeout:
                raise sr.WaitTimeoutError("listening timed out while waiting for phrase to start")
            buffer = source.stream.read(source.CHUNK)
            if len(buffer) == 0:
                break
            frames.append(buffer)
            if len(frames) > quiet_n:
                frames.popleft()
            energy = audioop.rms(buffer, source.SAMPLE_WIDTH)
            if energy > rec.energy_threshold:
                break
            adjust(energy)
        live = begin() if begin else None
        if live is not None and frames:
            live.add(b"".join(frames), True)
        paused = count = 0
        start = elapsed
        while True:                                          # until the phrase ends
            elapsed += sec
            if phrase_time_limit and elapsed - start > phrase_time_limit:
                break
            buffer = source.stream.read(source.CHUNK)
            if len(buffer) == 0:
                break
            frames.append(buffer)
            count += 1
            energy = audioop.rms(buffer, source.SAMPLE_WIDTH)
            paused = 0 if energy > rec.energy_threshold else paused + 1
            if live is not None:
                live.add(buffer, paused <= quiet_n)          # quiet beyond quiet_n is cut from the end below
            if paused > pause_n:
                break
            adjust(energy)
        if count - paused >= phrase_n or len(buffer) == 0:
            break
    for _ in range(paused - quiet_n):
        frames.pop()
    return sr.AudioData(b"".join(frames), source.SAMPLE_RATE, source.SAMPLE_WIDTH), live


def listen_in_background(rec, source, on_phrase, begin, phrase_time_limit=None):
    """Recognizer.listen_in_background with capture(). on_phrase(audio, live) must not block: the microphone waits
    for it. Returns the same stopper(wait_for_stop=True)."""
    import speech_recognition as sr
    running = threading.Event()
    running.set()

    def loop():
        with source as s:
            while running.is_set():
                try:
                    audio, live = capture(rec, s, 1, phrase_time_limit, begin)
                except sr.WaitTimeoutError:
                    continue
                if running.is_set():
                    on_phrase(audio, live)

    thread = threading.Thread(target=loop, name="LifeGuard-Listen", daemon=True)
    thread.start()

    def stopper(wait_for_stop=True):
        running.clear()
        if wait_for_stop:
            thread.join()
    return stopper
