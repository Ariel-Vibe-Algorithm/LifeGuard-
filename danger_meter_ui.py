# -*- coding: utf-8 -*-
"""danger_meter_ui.py - כרטיס "רמת הסכנה סביבך" במסך הבית. הלוגיקה והכללים: danger_meter.py."""
import tkinter as tk

import danger_meter
import ui_theme as T
from app_screens import run_bg, section_header

REFRESH_MS = 5000
STEPS = {"low": 1, "medium": 2, "high": 3, "unknown": 0}


def colors(level):
    return {"low": T.GREEN, "medium": T.YELLOW, "high": T.RED}.get(level, T.TEXT_MUTED)


class DangerMeterCard:
    def __init__(self, parent, app):
        self.app = app
        self._busy = False
        self._timer = None
        self.card, b = T.card(parent)
        self.card.pack(fill="x", pady=(0, 14))
        section_header(b, "🧭 רמת הסכנה סביבך",
                       "לפי האזור, השעה, מקומות בטוחים קרובים וצלילי סכנה. דיבור חזק לא מעלה את הרמה.")
        self.body = tk.Frame(b, bg=T.CARD_BG)
        self.level = T.label(self.body, "בודק...", 20, T.TEXT_MUTED, bold=True, anchor="e")
        self.level.pack(fill="x")
        self.bar = tk.Canvas(self.body, height=T.px(10), bg=T.CARD_BG, highlightthickness=0)
        self.bar.pack(fill="x", pady=(4, 6))
        self.bar.bind("<Configure>", lambda e: self._draw())
        self.why = T.label(self.body, "", 11, T.TEXT_SECONDARY, anchor="e", wraplength=440)
        self.why.pack(fill="x")
        self.note = T.label(self.body, "", 10, T.TEXT_MUTED, anchor="e", wraplength=440)
        self.note.pack(fill="x", pady=(4, 0))
        for w in (self.why, self.note):
            T.autowrap(w)
        self.button = T.big_button(b, "", self.toggle, bg=T.CARD_BG_ALT, size=10, pady=4)
        self.button.pack(side="bottom", anchor="w", pady=(8, 0))
        self.on = danger_meter.enabled(app.username)
        self.shown = "unknown"
        self._layout()

    def _layout(self):
        self.button.configure(text="כיבוי" if self.on else "הפעלה")
        if self.on:
            self.body.pack(fill="x")
        else:
            self.body.pack_forget()

    def toggle(self):
        self.on = not self.on
        danger_meter.set_enabled(self.app.username, self.on)
        self._layout()
        self.refresh()

    def refresh(self):
        """בדיקה ברקע, וחוזר חלילה כל 5 שניות כל עוד המצב פעיל והכרטיס קיים."""
        if self._timer is not None:
            self.card.after_cancel(self._timer)
            self._timer = None
        if not self.on or not self.card.winfo_exists():
            return
        self._timer = self.card.after(REFRESH_MS, self._tick)
        if not self._busy and self.card.winfo_ismapped():
            self._busy = True
            run_bg(self.app, self.app.engine.danger_level, self._apply, self._failed)

    def _tick(self):
        self._timer = None
        self.refresh()

    def _failed(self, _exc):
        self._apply({"level": "unknown", "level_he": danger_meter.LEVEL_HE["unknown"], "up": [], "down": [],
                     "notes": ["הבדיקה נכשלה. ננסה שוב בעוד כמה שניות."]})

    def _apply(self, r):
        self._busy = False
        if r is None or not self.on or not self.card.winfo_exists():
            return
        self.shown = r["level"]
        self.level.configure(text=r["level_he"], fg=colors(r["level"]))
        self.why.configure(text="\n".join([f"▲ {x}" for x in r["up"]] + [f"▼ {x}" for x in r["down"]]))
        self.note.configure(text="\n".join(r["notes"]))
        self._draw()

    def _draw(self):
        w, h, gap = self.bar.winfo_width(), T.px(10), T.px(4)
        seg = (w - 2 * gap) / 3
        self.bar.delete("all")
        for i in range(3):                       # מימין לשמאל, כמו הטקסט
            x1 = w - i * (seg + gap)
            self.bar.create_rectangle(x1 - seg, 0, x1, h, outline="",
                                      fill=colors(self.shown) if i < STEPS[self.shown] else T.CARD_BG_ALT)
