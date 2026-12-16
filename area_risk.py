# -*- coding: utf-8 -*-
"""
area_risk.py - how risky is the area the user is in right now, as one number for the sound detector.

The number is the area's crime rate relative to its city median (police cases per resident, statistical area 2011,
empirical-Bayes smoothed), from the same grid the server uses (server/risk_factors_layer.py,
models/risk_factors_grid.json.gz). 1.0 = a typical area of that city, 2.0 = twice the median.

Rules (the evaluation is on docs/index.html):
- No grid, no location, or an area we have no data for -> None. None never means "safe": the sound detector then
  keeps its base sensitivity (sound_danger.threshold treats None like 1.0).
- The value only makes the sound detector *more* sensitive in riskier areas; a low-crime area never makes it less
  sensitive than the base (sound_danger clamps the ratio at 1.0 from below).
- The last value is cached for the continuous listener (hazard_monitor), which has no location of its own.
"""
import math
import threading
import time

LAST_MAX_AGE_S = 15 * 60          # the area of a fix older than this is not "where the user is now"

_LOCK = threading.Lock()
_STATE = {"grid": None, "loaded": False, "last": None, "last_at": 0.0}


def _grid():
    with _LOCK:
        if not _STATE["loaded"]:
            _STATE["loaded"] = True
            try:
                from server.risk_factors_layer import RiskFactors
                g = RiskFactors.load()
                _STATE["grid"] = g if g.available else None
            except Exception:  # noqa: BLE001 - no grid = no area context, never an error
                _STATE["grid"] = None
        return _STATE["grid"]


def ratio_at(location, grid=None, now=None):
    """location {"lat","lon",...} -> the area's crime ratio to the city median (float), or None if unknown."""
    if not location or location.get("lat") is None or location.get("lon") is None:
        return None
    g = grid if grid is not None else _grid()
    if g is None:
        set_current(None, now=now)              # no area data where the user is now -> forget the old area
        return None
    try:
        a = g.area_context(float(location["lat"]), float(location["lon"]))
        r = (a or {}).get("eb_ratio")
        r = None if r is None else float(r)
    except Exception:  # noqa: BLE001
        r = None
    if r is not None and not math.isfinite(r):
        r = None                                # bad data = unknown, not "safe" and not "detection off"
    set_current(r, now=now)
    return r


def set_current(ratio, now=None):
    with _LOCK:
        _STATE["last"] = None if ratio is None else float(ratio)
        _STATE["last_at"] = time.time() if now is None else now


def current_ratio(now=None):
    """The last known area ratio, if it is recent enough; otherwise None (= base sensitivity)."""
    now = time.time() if now is None else now
    with _LOCK:
        if _STATE["last"] is None or now - _STATE["last_at"] > LAST_MAX_AGE_S:
            return None
        return _STATE["last"]


def _reset_for_tests():
    with _LOCK:
        _STATE.update(grid=None, loaded=False, last=None, last_at=0.0)
