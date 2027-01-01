# -*- coding: utf-8 -*-
"""
שיח אלים (danger_speech.py): מתריע על איומים / תחינות / קללות בצעקות שחוזרות, לא על קללה אחת ולא על קול חזק לבדו.
קבוע בחשבון של ילד/ה עם הורה מקושר; מבוגר/ת בוחר/ת בפרופיל. בלי SOS, בלי שמירת מילים.
"""
import json
import time

import numpy as np
import pytest

import danger_speech as DS
import hazard_alerts as HA
import hazard_monitor as HM
import incident_store

LOUD, QUIET = 0.4, 0.02


def tone(a, s=1.5):
    return (a * np.sin(np.linspace(0, 3000 * s, int(16000 * s)))).astype(np.float32)


def talk(*said, step=3.0, transcribe=lambda x, sr, lang: "", multi=lambda x, sr: ("", None)):
    """[(טקסט, עוצמה)] אחרי כמה משפטים רגילים -> סוגי ההתראות."""
    out = []
    m = DS.Monitor("dana", out.append, transcribe=transcribe, transcribe_multi=multi)
    now = 1000.0
    for _ in range(6):
        m.process(["מה שלומך היום"], tone(QUIET), now=now)
        now += step
    for text, a in said:
        m.process([text], tone(a), now=now)
        now += step
    return [d["meta"]["kind"] for d in out]


# ---------------------------------------------------------------- מילון
def test_lexicon_is_well_formed():
    lex = DS.lexicon()
    assert {"he", "en", "ru", "ar"} <= set(lex)
    for lang, d in lex.items():
        assert d["name_he"]
        for kind in DS.KINDS:
            assert d[kind] and len(set(d[kind])) == len(d[kind]), (lang, kind)
            assert all(DS.SL.normalize_tokens(p) for p in d[kind])


@pytest.mark.parametrize("text,kind", [
    ("אני אהרוג אותך", "threat"), ("ארצחותך", "threat"), ("אך נוק אותך", "threat"), ("תיזהר יש לי סכין", "threat"), ("אל תיגע בי", "plea"), ("אתה סתם מטומטם", "abuse"),
    ("I'll kill you", "threat"), ("I'm going to hurt you", "threat"), ("don't touch me", "plea"), ("shut up", "abuse"),
    ("я тебя убью", "threat"), ("отпусти меня", "plea"), ("Заткнись", "abuse"),
    ("رح اقتلك", "threat"), ("لا تلمسني", "plea"), ("يا كلب", "abuse")])
def test_finds_each_kind_in_each_language(text, kind):
    assert DS.find(text)[kind]


@pytest.mark.parametrize("text", [
    "אהבתי אותך מאוד", "אני אחבק אותך", "הם החלו לעזוב את הבית", "חינוכית אך הם גדלים", "הוא יהרוג אותו בסרט", "אני אשמור אותך בלב", "הוא דפק בדלת", "תוציא את הזבל בבקשה", "אני רוצה כוס מים", "המזונות שולמו", "אפס מעלות בחוץ",
    "יש לי שיעור", "הכלב שלי חמוד", "this will not kill you", "I will help you", "the slope is steep",
    "у меня есть собака", "كلب جميل"])
def test_everyday_sentences_do_not_match(text):
    assert not any(DS.find(text).values()), DS.find(text)


# ---------------------------------------------------------------- הכלל
def test_one_curse_or_loud_talk_alone_never_alerts():
    assert talk(("איזה מטומטם", LOUD)) == []
    assert talk(*[("יופי איזה משחק", LOUD)] * 6) == []
    assert talk(("אתה מטומטם", QUIET), ("יא זבל", QUIET), ("בן זונה", QUIET), ("מניאק", QUIET)) == []
    assert talk(("אל תיגע בי", LOUD)) == []


def test_violent_talk_alerts():
    assert talk(("אתה מטומטם", LOUD), ("יא זבל בן זונה", LOUD)) == ["abuse"]
    assert talk(("אני אהרוג אותך", LOUD)) == ["threat"]
    assert talk(("אני אהרוג אותך", QUIET), ("יש לי סכין", QUIET)) == ["threat"]
    assert talk(("אל תיגע בי", LOUD), ("תעזוב אותי", QUIET)) == ["plea"]


def test_far_apart_sentences_are_not_one_conversation():
    assert talk(("אתה מטומטם", LOUD), ("יא זבל בן זונה", LOUD), step=DS.WINDOW_S + 1) == []


def test_loud_is_relative_to_this_microphone():
    ld = DS.Loudness()
    assert [ld.loud(-30) for _ in range(8)][-1] is False and ld.loud(-20) and not ld.loud(-28)
    ld2 = DS.Loudness()
    assert [ld2.loud(-14) for _ in range(8)][-1] is False                 # מיקרופון רגיש: דיבור רגיל הוא לא צעקה


def test_other_languages_are_transcribed_only_when_there_is_a_reason(monkeypatch):
    monkeypatch.setattr(DS, "heard_languages", lambda: ["he", "ru"])
    asked = []

    def tr(x, sr, lang):
        asked.append(lang)
        return "я тебя убью"
    assert talk(("בלה", QUIET), transcribe=tr) == [] and asked == []
    assert talk(("בלה", LOUD), transcribe=tr) == ["threat"] and asked == ["ru"]


def test_multilingual_model_only_when_needed():
    asked = []

    def multi(x, sr):
        asked.append(1)
        return "رح اقتلك", "ar"
    assert talk(("בלה", QUIET), multi=multi) == [] and not asked
    assert talk(("אני אהרוג אותך", LOUD), multi=multi) == ["threat"] and not asked     # העברית כבר שמעה
    assert talk(("בלה", LOUD), multi=multi) == ["threat"] and len(asked) == 1


@pytest.mark.parametrize("text,lang,kind", [
    ("راح أقطلك", "ar", "threat"), ("لا تلمسنيي", "ar", "plea"), ("je vais te tuer", "fr", "threat"),
    ("te voy a matar", "es", "threat"), ("я тебе вб'ю", "uk", "threat")])
def test_multilingual_languages_and_arabic_mistakes(text, lang, kind):
    assert DS.find(text, lang)[kind]


def test_unsupported_language_from_the_model_is_ignored(monkeypatch):
    import threading
    from types import SimpleNamespace
    res = SimpleNamespace(text="blah", lang="am")
    rec = SimpleNamespace(create_stream=lambda: SimpleNamespace(accept_waveform=lambda *a: None, result=res),
                          decode_stream=lambda s: None)
    monkeypatch.setattr(DS.SL, "_load", lambda lang: (rec, threading.Lock()))
    assert DS.SL.transcribe_multi(tone(LOUD), 16000) == ("", None)
    res.lang = "ar"
    assert DS.SL.transcribe_multi(tone(LOUD), 16000) == ("blah", "ar")


def test_heard_languages_are_the_installed_ones(monkeypatch):
    monkeypatch.setattr(DS.SL, "is_available", lambda c: c in ("he", DS.SL.MULTI))
    assert DS.heard_languages() == ["he", "ar", "uk", "fr", "es"]
    monkeypatch.setattr(DS.SL, "is_available", lambda c: c == "he")
    assert DS.heard_languages() == ["he"]


# ---------------------------------------------------------------- התראה
def _monitor(prefs=None):
    shown = []
    return HM.HazardMonitor("dana", on_alert=lambda k, a: shown.append((k, a)),
                            prefs_fn=lambda: {**HA.DEFAULTS, **(prefs or {})}), shown


def test_alert_keeps_no_words_and_goes_to_the_meter(temp_env):
    mon, shown = _monitor()
    d = DS.detection({"kind": "threat", "phrases": 1, "loud_phrases": 1}, child=False)
    mon._emit([d], [], None, time.time())
    assert shown[0][1]["category"] == "violent_speech"
    assert mon.recent_sounds()[0]["category"] == "violent_speech"
    rec = json.dumps(HA.list_alerts("dana")[0]["record"], ensure_ascii=False)
    assert "threat" in rec and "אהרוג" not in rec
    assert "אהרוג" not in HA.contacts_message(shown[0][1])


def test_alert_survives_a_busy_computer(temp_env):
    mon, shown = _monitor()
    mon._analyze = lambda x, sr: time.sleep(0.05)
    mon.report_speech(DS.detection({"kind": "threat", "phrases": 1, "loud_phrases": 1}, child=False))
    for i in range(30):
        mon.feed_window(i, np.zeros(24000, np.float32))
    mon.start()
    end = time.time() + 5
    while not shown and time.time() < end:
        time.sleep(0.02)
    mon.stop()
    assert len(shown) == 1


def test_popup_switch_hides_it_for_an_adult_but_not_for_a_child(temp_env):
    for child, n in ((False, 0), (True, 1)):
        mon, shown = _monitor({"popups": False})
        mon._emit([DS.detection({"kind": "abuse", "phrases": 2, "loud_phrases": 2}, child)], [], None, time.time())
        assert len(shown) == n


def test_code_words_never_reach_the_speech_check():
    import voice_trigger_module as V
    heard = []
    li = V.VoiceTriggerListener(secret_word="loud alarm", silent_phrase="quiet alert", cancel_phrase="cancel now",
                                on_speech=lambda texts, audio: heard.append(texts))
    li._running = True
    for text in ("quiet alert please", "I will kill you"):
        V.speech_local.recognize_speech, keep = (lambda *a, _t=text, **k: [_t]), V.speech_local.recognize_speech
        try:
            li._on_audio_chunk(None, b"\x00\x00" * 16000)
        finally:
            V.speech_local.recognize_speech = keep
    assert heard == [["I will kill you"]]


# ---------------------------------------------------------------- ילד/ה מול מבוגר/ת
def _link(**kw):
    return {"my_role": "child", "status": "active", "child_age": 12, "created_at": time.time(), **kw}


def test_adult_can_switch_child_cannot(temp_env):
    assert DS.enabled("dana") and DS.set_enabled("dana", False) is False and not DS.enabled("dana")
    assert DS.update_child("dana", {"links": [_link()]}) is True
    assert DS.enabled("dana") and DS.set_enabled("dana", False) is True and DS.enabled("dana")
    assert DS.update_child("dana", {"links": [_link(my_role="guardian")]}) is False      # ההורה הוא לא הילד/ה
    assert not DS.enabled("dana")                                                         # הבחירה של המבוגר נשמרה


def test_child_lock_ends_at_18_and_survives_offline(temp_env):
    DS.update_child("kid", {"links": [_link(child_age=17)]})
    assert DS.is_child("kid") and not DS.is_child("kid", now=time.time() + 1.1 * 365.25 * 86400)


def test_server_a_child_cannot_unlock_but_the_parent_can(tmp_path):
    from server.lifeguard_server import LifeGuardService
    s = LifeGuardService(str(tmp_path / "p.db"))
    try:
        for u in ("mom", "kid"):
            s.register(u, "StrongPass!2026")

        def locked(user="kid"):
            return s.my_guardian_links(user)["child_lock_until"] > time.time()
        first = s.guardian_invite("mom", "kid", "guardian", child_age=12)
        assert not locked()                                                    # הילד/ה עוד לא אישר/ה
        s.guardian_approve("kid", first["id"])
        assert locked() and not locked("mom")
        s.guardian_revoke("kid", first["id"])
        assert locked()                                                        # ביטול ע"י הילד/ה לא פותח
        second = s.guardian_invite("mom", "kid", "guardian", child_age=12)
        s.guardian_approve("kid", second["id"])
        s.guardian_revoke("mom", second["id"])
        assert not locked()                                                    # ההורה שחרר/ה
    finally:
        s.close()


def test_feed_is_ignored_when_off(temp_env):
    m = DS.Monitor("dana", lambda d: None)
    DS.set_enabled("dana", False)
    m.feed(["אהרוג אותך"], tone(LOUD))
    assert m._q.empty() and m._thread is None
