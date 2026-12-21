# -*- coding: utf-8 -*-
"""
false_alarm_memory.py - the danger-sound listener remembers what this user already marked "false alarm".

When the user answers a danger-sound popup with "התראת שווא", the fingerprints of the windows that fired are kept
(sound_danger.window_details: 768 numbers per 1.5 s window from the CLAP encoder; not audio, it cannot be played back).
Later, a window that is very similar to one of them (cosine >= SIMILARITY) does not pop up again - unless its score is
at or above SAFETY_FLOOR: a clearly stronger sound always alerts, however similar.

Only the continuous listener's popup uses it. The risk assessment after SOS / a trigger never does.
Kept on this computer only: encrypted at rest (storage.protect_text, DPAPI), never synced or sent. Up to MAX_ITEMS
fingerprints, each for MAX_AGE_DAYS; the user can see the count and clear it in settings. Fingerprints from another
model version are ignored (a different encoder = a different space).

The numbers (simulated on out-of-fold scores: m3/false_alarm_memory.md): at the listener's "high" level, popups from a
source the user already dismissed fell from 7.3% to 3.7% of later clips, and real dangers hidden by someone's memory
were 0.02% on average (worst user 0.5%; 0 of 47 from the very same source).
"""
import base64
import json
import threading
import time

import numpy as np

KEY = "sound_false_alarm_memory"
SIMILARITY = 0.8            # cosine in the SVM's standardised space; 0.7 hid more real danger at "high" (simulation)
SAFETY_FLOOR = 1.3          # SVM score (models/sound_danger_clap.npz scale): at or above it, always alert
MAX_ITEMS = 100
MAX_AGE_DAYS = 180
_LOCK = threading.Lock()


def _load(username):
    import incident_store
    import storage
    raw = incident_store.get_setting(username, KEY)
    if not raw:
        return {"v": 1, "items": []}
    try:
        d = json.loads(storage.unprotect_text(raw))
        return d if isinstance(d, dict) and isinstance(d.get("items"), list) else {"v": 1, "items": []}
    except Exception:  # noqa: BLE001 - unreadable memory = empty memory (never blocks an alert)
        return {"v": 1, "items": []}


def _save(username, d):
    import incident_store
    import storage
    incident_store.set_setting(username, KEY, storage.protect_text(json.dumps(d)))


def _fresh(items, model, now):
    cutoff = now - MAX_AGE_DAYS * 86400
    return [it for it in items if it.get("model") == model and float(it.get("ts", 0)) >= cutoff]


def _vec(it):
    return np.frombuffer(base64.b64decode(it["fp"]), dtype="<f2").astype(np.float64)


def add(username, fingerprints, model, now=None):
    """Remember these fingerprints (rows) as this user's false alarm. Returns how many are kept now."""
    now = time.time() if now is None else now
    fps = np.atleast_2d(np.asarray(fingerprints, np.float64))
    with _LOCK:
        d = _load(username)
        items = _fresh(d["items"], model, now)
        for f in fps:
            n = np.linalg.norm(f)
            if not np.isfinite(n) or n == 0:
                continue
            items.append({"ts": now, "model": model,
                          "fp": base64.b64encode((f / n).astype("<f2").tobytes()).decode("ascii")})
        d["items"] = items[-MAX_ITEMS:]
        _save(username, d)
        return len(d["items"])


def remembered(username, fingerprint, score, model, now=None):
    """True = this window is a sound the user already marked false alarm, and not strong enough to override."""
    if score is None or float(score) >= SAFETY_FLOOR:
        return False
    now = time.time() if now is None else now
    items = _fresh(_load(username)["items"], model, now)
    if not items:
        return False
    f = np.asarray(fingerprint, np.float64)
    n = np.linalg.norm(f)
    if not np.isfinite(n) or n == 0:
        return False
    M = np.vstack([_vec(it) for it in items])
    sims = (M @ (f / n)) / np.maximum(np.linalg.norm(M, axis=1), 1e-12)
    return bool(sims.max() >= SIMILARITY)


def count(username, model=None, now=None):
    now = time.time() if now is None else now
    items = _load(username)["items"]
    return len(_fresh(items, model, now)) if model else len(items)


def clear(username):
    with _LOCK:
        _save(username, {"v": 1, "items": []})
