# -*- coding: utf-8 -*-
"""
זיהוי מהיר (phrase_stream.py): אותו מקטע קול ואותם חלונות בדיוק כמו קודם, אבל כל חלון מנותח ברגע שהוקלט.
- capture() מחזיר בדיוק את הבייטים ש-SpeechRecognition.listen מחזיר, והחלונות החיים זהים לחלונות של המקטע השלם.
- אותן החלטות: אותו צליל במד ואותה התראה אחת, גם כשהצעקה נמשכת על פני כמה חלונות.
"""
import time

import numpy as np
import pytest

import danger_meter as D
import hazard_monitor as HM
import phrase_stream as PS
import speech_local

sr = pytest.importorskip("speech_recognition")

RATE, CHUNK = 44100, 1024


class Mic:
    SAMPLE_RATE, SAMPLE_WIDTH, CHUNK = RATE, 2, CHUNK

    def __init__(self, x, on_read=None):
        self.raw = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        self.pos, self.stream, self.on_read = 0, self, on_read

    def read(self, n):
        out = self.raw[self.pos:self.pos + 2 * n]
        self.pos += 2 * n
        if self.on_read:
            self.on_read(self.pos / 2 / RATE)
        return out


Mic = type("Mic", (Mic, sr.AudioSource), {})


def sound(*parts, seed=0):
    """[(שניות, עוצמה)] -> אות."""
    rng = np.random.default_rng(seed)
    return np.concatenate([a * np.sin(np.linspace(0, 900 * s, int(s * RATE))) + 0.001 * rng.standard_normal(int(s * RATE))
                           for s, a in parts]).astype(np.float32)


SHAPES = {
    "short": [(1, 0), (0.9, .3), (2, 0)],
    "long": [(0.3, 0), (6.5, .3), (2, 0)],
    "pause inside": [(1, 0), (1.1, .3), (0.6, 0), (1.0, .3), (2, 0)],
    "pause at a window edge": [(1, 0), (0.75, .3), (0.7, 0), (0.4, .3), (2, 0)],
    "blip then sound": [(1, 0), (0.08, .3), (1.5, 0), (2.2, .3), (2, 0)],
    "limit inside a pause": [(1, 0), (3.3, .3), (0.75, 0), (3, .3), (2, 0)],
}


def recognizer():
    r = sr.Recognizer()
    r.energy_threshold = 300
    return r


@pytest.mark.parametrize("name", SHAPES)
def test_same_phrase_as_speech_recognition_and_same_windows(name):
    x = sound(*SHAPES[name])
    old_rec, new_rec, old_mic, new_mic = recognizer(), recognizer(), Mic(x), Mic(x)
    seen = 0
    while new_mic.pos < len(new_mic.raw) - 2 * RATE:
        early = []
        try:
            want = old_rec.listen(old_mic, 1, 4)
        except sr.WaitTimeoutError:
            with pytest.raises(sr.WaitTimeoutError):
                PS.capture(new_rec, new_mic, 1, 4)
            continue
        got, live = PS.capture(new_rec, new_mic, 1, 4,
                               lambda: PS.LivePhrase(RATE, 2, on_window=lambda p, w: early.append((p.id, w))))
        assert got.frame_data == want.frame_data and old_mic.pos == new_mic.pos
        assert old_rec.energy_threshold == new_rec.energy_threshold
        whole, _ = speech_local.audio_data_to_float(want)
        windows = HM.HazardMonitor._windows(whole, 16000)
        early = [w for pid, w in early if pid == live.id]
        assert len(early) == live.windows <= len(windows)
        assert live.windows == len(whole) // 24000 or live.windows == len(windows)
        for a, b in zip(early, windows):
            np.testing.assert_array_equal(a, b)
        seen += 1
    assert seen >= 1


def _report(level, confirmed=True):
    return {"quality": {"status": "ok"}, "events": [], "distress": None, "model_version": "m",
            "sound_danger": {"level": level, "probability": .9, "score": 1.0, "confirmed": confirmed, "model": "c"}}


def _run_live(mon, phrases):
    """כל משפט = רשימת רמות לחלון; החלון האחרון מגיע רק בסוף המשפט."""
    levels = iter([lv for p in phrases for lv in p])
    mon._analyze = lambda x, rate: _report(next(levels))
    now = 1000.0
    for pid, p in enumerate(phrases, 1):
        audio = np.zeros(24000 * len(p), np.float32)
        for _ in p[:-1]:
            now += 1.5
            mon._process_windows([audio[:24000]], 16000, now, pid)
        now += 1.5
        mon._process_rest(audio, len(p) - 1, pid, now=now)
    return now


def test_one_long_scream_is_one_sound_and_one_alert(temp_env, monkeypatch):
    shown, pushed = [], []
    mon = HM.HazardMonitor("dana", on_alert=lambda k, a: shown.append((k, a)), on_sounds=lambda: pushed.append(1),
                           prefs_fn=lambda: {**HM.HA.DEFAULTS, "danger_sound_listen": True, "danger_sound_walk_only": False})
    now = _run_live(mon, [["high", "high", "high"]])
    assert len(mon.recent_sounds()) == 1 and len(pushed) == 1
    assert [k for k, _ in shown] == ["new"] and shown[0][1]["count"] == 1
    assert D.sound_points(mon.recent_sounds(), now)[0] == 1            # לא נספר כחזרה


def test_repeat_is_still_two_phrases(temp_env):
    mon = HM.HazardMonitor("dana")
    now = _run_live(mon, [["high", "none"], ["none", "none"], ["none", "high"]])
    assert len(mon.recent_sounds()) == 2 and D.sound_points(mon.recent_sounds(), now)[0] == 2


def test_live_and_whole_phrase_decide_the_same(temp_env):
    rng = np.random.default_rng(1)
    for _ in range(40):
        phrases = [list(rng.choice(["none", "high"], size=rng.integers(1, 4), p=[.6, .4])) for _ in range(5)]
        live, whole = HM.HazardMonitor("a"), HM.HazardMonitor("a")
        now = _run_live(live, phrases)
        levels = iter([lv for p in phrases for lv in p])
        whole._analyze = lambda x, rate: _report(next(levels))
        t = 1000.0
        for p in phrases:
            t += 1.5 * len(p)
            whole.process(np.zeros(24000 * len(p), np.float32), now=t)
        assert len(live.recent_sounds()) == len(whole.recent_sounds())
        assert D.sound_points(live.recent_sounds(), now)[0] == D.sound_points(whole.recent_sounds(), now)[0]


def test_scream_is_reported_while_it_lasts(temp_env):
    """צעקה של 6 שניות: מדווחת אחרי חלון אחד, לא אחרי 4 שניות."""
    clock, found = [0.0], []
    mon = HM.HazardMonitor("dana", analyze=lambda x, rate: _report("high" if np.abs(x).max() > .1 else "none"),
                           on_sounds=lambda: found.append(clock[0]))
    mic = Mic(sound((1, 0), (6, .3), (1, 0)), on_read=lambda t: clock.__setitem__(0, t))
    PS.capture(recognizer(), mic, None, 4, lambda: PS.LivePhrase(
        RATE, 2, on_window=lambda p, w: mon._process_windows([w], 16000, 1000 + clock[0], p.id)))
    assert len(found) == 1 and found[0] - 1.0 <= 1.6                    # שניות מתחילת הצעקה


def test_queue_drops_the_oldest_window_and_never_blocks():
    mon = HM.HazardMonitor("x")
    t = time.time()
    for i in range(20):
        mon.feed_window(1, i)
    assert time.time() - t < 0.5 and mon.stats["skipped_busy"] == 20 - HM.QUEUE_WINDOWS
    assert mon._q.get_nowait()[1] == 20 - HM.QUEUE_WINDOWS


@pytest.mark.skipif(not speech_local.is_available("he"), reason="local Hebrew model not installed")
def test_live_text_equals_whole_phrase_text():
    x = sound((0.5, 0), (2.5, .2), (0.5, 0))[::3][:52000]
    live = speech_local.LiveTranscriber(["he"])
    for i in range(0, 40000, 370):
        live.feed(x[i:min(i + 370, 40000)])
    whole = speech_local.transcribe(x, 16000, "he")
    assert live.texts(x) == ([whole] if whole else [])
