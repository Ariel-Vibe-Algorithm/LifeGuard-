# -*- coding: utf-8 -*-
"""
appearance.py - הגדרות מראה (בהיר / כהה / לפי Windows), ניגודיות גבוהה והפחתת תנועה.

נשמרות פעמיים: למשתמש/ת, ול"מכשיר" (__device__) - כדי שגם מסך ההתחברות, שנבנה לפני שידוע מי מתחבר/ת,
ייפתח במראה האחרון שנבחר. ההחלפה נכנסת לתוקף בהפעלה הבאה (הממשק נבנה עם הצבעים פעם אחת).
"""

import incident_store

DEVICE_OWNER = "__device__"


def device_setting(key, default=None, username=None):
    try:
        return incident_store.get_setting(username or DEVICE_OWNER, key, default)
    except Exception:  # noqa: BLE001
        return default


def load_theme_setting(username=None):
    """"light" / "dark" / "system" - של המשתמש/ת, ואם אין - של המכשיר (הבחירה האחרונה)."""
    v = device_setting("theme", None, username) if username else None
    return v or device_setting("theme", "light")


def load_reduce_motion(username=None):
    v = device_setting("reduce_motion", None, username) if username else None
    return v if v is not None else device_setting("reduce_motion", None)


def load_high_contrast(username=None):
    """"1" / "0", או None = לפי Windows (הגדרות > נגישות > ערכות ניגודיות)."""
    v = device_setting("high_contrast", None, username) if username else None
    return v if v is not None else device_setting("high_contrast", None)


def load_text_scale(username=None):
    """גודל הטקסט של המשתמש/ת, ואם אין - של המכשיר (כדי שגם מסך ההתחברות ייפתח בגודל שנבחר)."""
    v = device_setting("text_scale", None, username) if username else None
    return v or device_setting("text_scale", "normal")


def apply(username=None):
    """טוען ומחיל את כל הגדרות המראה. לקרוא לפני בניית הממשק."""
    import ui_theme
    ui_theme.set_scale(load_text_scale(username))
    ui_theme.set_high_contrast(load_high_contrast(username))
    ui_theme.apply_theme(load_theme_setting(username))
    ui_theme.set_reduced_motion(load_reduce_motion(username))


def save_appearance(username, theme=None, reduce_motion=None, high_contrast=None, text_scale=None):
    for owner in (username, DEVICE_OWNER):
        if not owner:
            continue
        try:
            if theme is not None:
                incident_store.set_setting(owner, "theme", theme)
            if reduce_motion is not None:
                incident_store.set_setting(owner, "reduce_motion", reduce_motion)
            if high_contrast is not None:
                incident_store.set_setting(owner, "high_contrast", high_contrast)
            if text_scale is not None:
                incident_store.set_setting(owner, "text_scale", text_scale)
        except Exception:  # noqa: BLE001
            pass
