# -*- coding: utf-8 -*-
"""load_once.py - one thread at a time in a lazy model loader, so a second caller waits for the model instead of
seeing "already loaded" while it is still loading (and concluding that there is no model)."""
import functools
import threading


def locked(fn):
    lock = threading.RLock()

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with lock:
            return fn(*args, **kwargs)
    return wrapper
