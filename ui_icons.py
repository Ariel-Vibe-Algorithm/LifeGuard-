# -*- coding: utf-8 -*-
"""
ui_icons.py
סט האייקונים של LifeGuard ל-Windows: קווים אחידים, חדים בכל DPI, בצבע הטקסט שלידם.

למה לא אמוג'י: Tk מצייר אותם בגופן אחר, כל אחד בגודל ובעובי אחר, ולחלקם רוחב ריק נוסף (נמדד בצילומי מסך).
המקור: גופן האייקונים שמותקן עם Windows (Segoe Fluent Icons ב-Windows 11, ‏Segoe MDL2 ב-Windows 10), מצויר עם Pillow.
אייקון שאין לו צורה מתאימה בגופן (סיכת מיקום, סירנה, עזרה ראשונה, מפה, מעגל ביטחון) מצויר כאן.
אין הורדה ואין קובץ נוסף. אין גופן כזה במחשב? has_icon מחזיר False, והממשק מציג את האמוג'י כמו קודם.

המודול לא מכיר את Tk: מחזיר מסכה (L) בלבד. הצבע וההצבה ב-ui_theme.py.
"""

import math
import os
from functools import lru_cache

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:  # noqa: BLE001
    HAS_PIL = False

SS = 4
_FONT_FILES = ("SegoeIcons.ttf", "segmdl2.ttf")

# name -> code point in the Windows icon font
GLYPHS = {
    "home": 0xE80F, "directions": 0xE816, "people": 0xE716, "group": 0xE902, "person": 0xE77B, "add_person": 0xE8FA,
    "warning": 0xE7BA, "alert": 0xE783, "ok": 0xE930, "error": 0xEA39, "check": 0xE73E, "close": 0xE711,
    "shield": 0xEA18, "mic": 0xE720, "clock": 0xE823, "history": 0xE81C, "timer": 0xE916, "phone": 0xE717,
    "send": 0xE724, "save": 0xE74E, "chat": 0xE8BD, "megaphone": 0xE789, "search": 0xE721, "gear": 0xE713,
    "lock": 0xE72E, "refresh": 0xE72C, "sync": 0xE895, "trash": 0xE74D, "pulse": 0xE95E, "heart": 0xEB51,
    "edit": 0xE70F, "camera": 0xE722, "video": 0xE714, "bell": 0xEA8F, "bell_off": 0xE7ED, "walk": 0xE805,
    "car": 0xE804, "palette": 0xE790, "sun": 0xE706, "moon": 0xE708, "computer": 0xE977, "play": 0xE768,
    "pause": 0xE769, "stop": 0xE71A, "record": 0xE7C8, "plus": 0xE710, "link": 0xE71B, "mail": 0xE715,
    "key": 0xE8D7, "bulb": 0xEA80, "bolt": 0xE945, "power": 0xE7E8, "badge": 0xEC1B, "checklist": 0xF0E3,
    "tasks": 0xE9D5, "info": 0xE946, "help": 0xE9CE, "sound": 0xE767, "mute": 0xE74F, "globe": 0xE774,
    "layers": 0xE81E, "robot": 0xE99A, "flame": 0xECAD, "contacts": 0xE780, "id": 0xE779, "tag": 0xE8EC,
    "document": 0xE8A5, "archive": 0xE7B8, "folder": 0xE8B7, "news": 0xE12A, "cloud": 0xE753, "tower": 0xEC05,
    "blocked": 0xF140, "hidden": 0xED1A, "eye": 0xE7B3, "undo": 0xE7A7, "mobile": 0xE8EA, "sliders": 0xE9E9,
    "exit": 0xF3B1, "up": 0xE898, "skip": 0xE893, "speak": 0xED15, "target": 0xE81D, "chart": 0xE9D2,
    "star": 0xE735, "city": 0xE825, "chevron_left": 0xE76B, "chevron_right": 0xE76C, "chevron_down": 0xE70D,
    "chevron_up": 0xE70E, "minus": 0xE738, "checkbox": 0xE73A, "keyboard": 0xE765,
}
DRAWN = ("pin", "siren", "first_aid", "map", "circle", "dot")

EMOJI_ICONS = {
    "ℹ": "info", "⚠": "warning", "✅": "ok", "✔": "ok", "❌": "error", "❗": "alert", "✓": "check", "✗": "close", "✕": "close",
    "📍": "pin", "🚨": "siren", "🆘": "siren", "🎙": "mic", "🎤": "mic", "⏳": "timer", "⌛": "timer", "⏱": "timer",
    "⏰": "clock", "🕘": "history", "📡": "tower", "🛰": "tower", "🛡": "shield", "🦺": "shield", "💬": "chat",
    "📢": "megaphone", "🧪": "tasks", "🚶": "walk", "🚸": "walk", "📨": "mail", "📧": "mail", "💾": "save", "📞": "phone",
    "☎": "phone", "✆": "phone", "🧭": "directions", "🗺": "map", "🤫": "mute", "🔇": "mute", "🔊": "sound",
    "👮": "badge", "👪": "group", "👥": "people", "🤝": "people", "🔒": "lock", "🔐": "lock", "🔄": "refresh",
    "🔎": "search", "🔍": "search", "🩺": "pulse", "⚕": "pulse", "💊": "pulse", "⚙": "gear", "🔧": "gear",
    "🔴": "record", "⏺": "record", "👤": "person", "📝": "edit", "🧠": "robot", "🗑": "trash", "🧹": "trash",
    "🌐": "globe", "▶": "play", "⏸": "pause", "⏹": "stop", "⏭": "skip", "📤": "send", "📷": "camera", "📹": "video",
    "🎬": "video", "🌙": "moon", "🌑": "moon", "☀": "sun", "📰": "news", "🙋": "heart", "🙏": "heart", "📋": "checklist",
    "🖥": "computer", "🚑": "first_aid", "🩹": "first_aid", "🏥": "first_aid", "☠": "warning", "❓": "help",
    "🔔": "bell", "🔕": "bell_off", "📲": "mobile", "📵": "blocked", "⚡": "bolt", "⚖": "sliders", "🎚": "sliders",
    "🚫": "blocked", "⛔": "blocked", "🛑": "blocked", "⏻": "power", "🪪": "id", "🗂": "folder", "🔑": "key",
    "🕶": "hidden", "👁": "eye", "🏠": "home", "↩": "undo", "🗣": "speak", "⭕": "target", "◎": "target",
    "🚦": "chart", "📊": "chart", "🌦": "cloud", "🎨": "palette", "🚕": "car", "🚒": "flame", "📄": "document",
    "🧾": "document", "📦": "archive", "💡": "bulb", "☑": "checkbox", "⬆": "up", "🚪": "exit", "🏷": "tag",
    "➕": "plus", "＋": "plus", "➖": "minus", "－": "minus", "📇": "contacts", "🔗": "link", "🌆": "city", "★": "star",
    "●": "dot", "⌨": "keyboard", "🔙": "chevron_right",
}


@lru_cache(maxsize=1)
def _font_paths():
    base = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    return tuple(p for p in (os.path.join(base, f) for f in _FONT_FILES) if os.path.exists(p)) if HAS_PIL else ()


@lru_cache(maxsize=64)
def _font(path, size):
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=256)
def _glyph_font(name):
    """הגופן הראשון שיש בו את הצורה (תו חסר מצויר כמלבן ריק, ולכן משווים לתו שבטוח חסר)."""
    ch = chr(GLYPHS[name])
    for path in _font_paths():
        try:
            f = _font(path, 32)
            if bytes(f.getmask(ch)) != bytes(f.getmask("\uffff")) and f.getmask(ch).getbbox():
                return path
        except (OSError, ValueError):
            continue
    return None


def has_icon(name):
    if not HAS_PIL:
        return False
    if name in DRAWN:
        return name != "circle" or _glyph_font("shield") is not None
    return name in GLYPHS and _glyph_font(name) is not None


def _glyph(name, S):
    m = Image.new("L", (S, S), 0)
    f = _font(_glyph_font(name), S)
    ImageDraw.Draw(m).text((S / 2, S / 2), chr(GLYPHS[name]), font=f, fill=255, anchor="mm")
    return m


def _drawn(name, S):
    u = S / 24.0
    w = max(1, int(round(1.55 * u)))
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)

    def line(*pts):
        p = [(x * u, y * u) for x, y in pts]
        d.line(p, fill=255, width=w, joint="curve")
        for x, y in (p[0], p[-1]):
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)

    def drop(cy, r, tip, fill):
        cx = 12.0
        a = math.acos(r / (tip - cy))
        tx, ty = r * math.sin(a), r * math.cos(a)
        d.ellipse(((cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u), fill=fill)
        d.polygon([((cx - tx) * u, (cy + ty) * u), ((cx + tx) * u, (cy + ty) * u), (cx * u, tip * u)], fill=fill)
    if name == "dot":
        d.ellipse((5.5 * u, 5.5 * u, 18.5 * u, 18.5 * u), fill=255)
    elif name == "pin":
        drop(9.8, 7.4, 22.4, 255)
        drop(9.8, 5.9, 20.0, 0)
        d.ellipse((9.2 * u, 7.0 * u, 14.8 * u, 12.6 * u), outline=255, width=w)
    elif name == "siren":
        d.rounded_rectangle((6.6 * u, 8.6 * u, 17.4 * u, 26 * u), radius=5.4 * u, outline=255, width=w)
        d.rectangle((0, 18.2 * u, S, S), fill=0)
        line((4.4, 19.6), (19.6, 19.6))
        line((12, 2.6), (12, 5.0))
        line((4.6, 5.2), (6.2, 6.9))
        line((19.4, 5.2), (17.8, 6.9))
    elif name == "first_aid":
        d.rounded_rectangle((3 * u, 3 * u, 21 * u, 21 * u), radius=4.4 * u, outline=255, width=w)
        line((12, 7.8), (12, 16.2))
        line((7.8, 12), (16.2, 12))
    elif name == "map":
        line((3.2, 6.4), (9, 3.9), (15, 6.4), (20.8, 3.9), (20.8, 17.6), (15, 20.1), (9, 17.6), (3.2, 20.1), (3.2, 6.4))
        line((9, 3.9), (9, 17.6))
        line((15, 6.4), (15, 20.1))
    elif name == "circle":                                 # shield + heart: "my safety circle"
        m = _glyph("shield", S)
        s = int(S * 0.44)
        hu = s / 24.0
        h = Image.new("L", (s, s), 0)
        hd = ImageDraw.Draw(h)
        hd.ellipse((1 * hu, 3 * hu, 13 * hu, 15 * hu), fill=255)
        hd.ellipse((11 * hu, 3 * hu, 23 * hu, 15 * hu), fill=255)
        hd.polygon([(2.4 * hu, 12.6 * hu), (21.6 * hu, 12.6 * hu), (12 * hu, 22.6 * hu)], fill=255)
        m.paste(255, ((S - s) // 2, int(S * 0.29)), h)
    return m


@lru_cache(maxsize=400)
def icon_mask(name, size):
    """מסכת L בגודל size x size פיקסלים פיזיים (דגימת-יתר פי 4)."""
    S = max(4, size) * SS
    m = _drawn(name, S) if name in DRAWN else _glyph(name, S)
    return m.resize((max(4, size), max(4, size)), Image.LANCZOS)
