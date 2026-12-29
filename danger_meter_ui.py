# -*- coding: utf-8 -*-
"""
danger_meter_ui.py - אינדיקטור קטן במסך הבית, מתחת ל"מצב הבטיחות שלך": "נראה בטוח" / "לא נשמעה סכנה" / "לא בטוח".
לחיצה פותחת חלון קטן: למה, ודירוג של המשתמש/ת. הלוגיקה והכללים: danger_meter.py.
"""
import tkinter as tk

import danger_meter
import ui_theme as T
from app_screens import run_bg

REFRESH_MS = 5000
ICON = {"low": "✓", "medium": "!", "high": "!", "off": "🎙️"}
FAILED = {"level": "off", "level_he": "הבדיקה נכשלה", "up": [], "down": [], "rated": None,
          "notes": ["הבדיקה נכשלה. ננסה שוב בעוד כמה שניות."]}


def colors(level):
    """(טקסט, רקע)"""
    return {"low": (T.GREEN, T.GREEN_BG), "medium": (T.YELLOW, T.YELLOW_BG),
            "high": (T.RED, T.RED_BG)}.get(level, (T.TEXT_MUTED, T.CARD_BG_ALT))


class DangerIndicator:
    def __init__(self, parent, app):
        self.app = app
        self.window = None
        self.result = None
        self._busy = False
        self._again = False
        self._timer = None
        self.on = danger_meter.enabled(app.username)
        self.button = T.PillButton(parent, text="", command=self.open, fill=T.CARD_BG_ALT, fg=T.TEXT_MUTED, size=12,
                                   padx=14, pady=6)
        self.button.pack(fill="x", pady=(4, 6))
        # שאלה שקטה מתחת לאינדיקטור: בלי חלון קופץ, בלי צליל ובלי לקחת מיקוד. בלי תשובה היא נעלמת לבד
        self.ask_row = tk.Frame(parent, bg=T.CARD_BG)
        T.label(self.ask_row, "שמענו משהו. הכול בסדר?", 12, T.TEXT, bold=True, anchor="e").pack(side="right")
        T.PillButton(self.ask_row, text="לא בטוח", command=lambda: self.answer(False), fill=T.RED_BG, fg=T.RED,
                     size=11).pack(side="left")
        T.PillButton(self.ask_row, text="הכול בסדר", command=lambda: self.answer(True), fill=T.GREEN_BG, fg=T.GREEN,
                     size=11).pack(side="left", padx=6)
        self._paint()

    def _paint(self):
        if not self.on:
            text, (fg, bg) = "המקום שלך: האינדיקטור כבוי", colors(None)
        elif self.result is None:
            text, (fg, bg) = "המקום שלך: בודק...", colors(None)
        else:
            r = self.result
            text = f"{ICON[r['level']]}  המקום שלך: {r['level_he']} · {'דירגת' if r['rated'] is not None else 'לדירוג'} ‹"
            fg, bg = colors(r["level"])
        self.button.configure(text=text, fg=fg, bg=bg)
        if self.on and self.result and self.result.get("ask"):
            self.ask_row.pack(fill="x", pady=(0, 6), after=self.button)
        else:
            self.ask_row.pack_forget()

    # ---------- רענון ----------
    def refresh(self):
        """בדיקה ברקע, וחוזר חלילה כל 5 שניות כל עוד האינדיקטור פעיל וקיים."""
        if not self.button.winfo_exists():
            return
        if self._timer is not None:
            self.button.after_cancel(self._timer)
            self._timer = None
        if not self.on:
            return
        self._timer = self.button.after(REFRESH_MS, self._tick)
        if self._busy:
            self._again = True                   # דירוג באמצע בדיקה: בודקים שוב מיד אחריה
        elif self.button.winfo_ismapped():
            self._busy = True
            run_bg(self.app, self.app.engine.danger_level, self._apply, lambda _e: self._apply(FAILED))

    def _tick(self):
        self._timer = None
        self._again = False
        self.refresh()

    def _apply(self, r):
        self._busy = False
        if not self.button.winfo_exists():
            return
        if self._again:
            self._again = False
            self.refresh()
            return
        if r is None or not self.on:
            return
        changed = r != self.result
        self.result = r
        if changed:
            self._paint()
            self._fill()

    # ---------- חלון: למה + דירוג ----------
    def open(self):
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            return
        w = self.window = tk.Toplevel(self.app.root)
        w.title("LifeGuard | המקום שבו אני נמצא/ת")
        w.configure(bg=T.BG)
        w.bind("<Escape>", lambda e: w.destroy())
        c, b = T.card(w)
        c.pack(fill="both", expand=True, padx=14, pady=14)
        self.title = T.label(b, "", 20, T.TEXT, bold=True, anchor="e")
        self.title.pack(fill="x")
        self.why = T.label(b, "", 11, T.TEXT_SECONDARY, anchor="e", wraplength=360)
        self.why.pack(fill="x", pady=(4, 0))
        self.note = T.label(b, "", 10, T.TEXT_MUTED, anchor="e", wraplength=360)
        self.note.pack(fill="x", pady=(4, 0))
        self.rate_box = tk.Frame(b, bg=T.CARD_BG)
        T.label(self.rate_box, "מה המצב לדעתך?", 13, T.TEXT, bold=True, anchor="e").pack(fill="x", pady=(14, 6))
        row = tk.Frame(self.rate_box, bg=T.CARD_BG)
        row.pack(fill="x")
        T.PillButton(row, text="בטוח כאן", command=lambda: self.rate(True), fill=T.GREEN_BG, fg=T.GREEN,
                     size=12).pack(side="right")
        T.PillButton(row, text="לא בטוח כאן", command=lambda: self.rate(False), fill=T.RED_BG, fg=T.RED,
                     size=12).pack(side="right", padx=8)
        hint = T.label(self.rate_box, "הדירוג תקף לשעה. \"לא בטוח\" גם מעלה את רמת הסיכון של המקום לשבועות הקרובים (נשמר רק אצלך). "
                       "הוא לא שולח התראה: בסכנה לוחצים SOS.", 10,
                       T.TEXT_MUTED, anchor="e", wraplength=340)
        hint.pack(fill="x", pady=(8, 0))
        foot = tk.Frame(b, bg=T.CARD_BG)
        foot.pack(side="bottom", fill="x", pady=(10, 0))
        self.switch = T.plain_button(foot, "", self.toggle, size=10)
        self.switch.pack(side="left")
        self.undo = T.plain_button(foot, "ביטול הדירוג", lambda: self.rate(None), size=10)
        for x in (self.why, self.note, hint):
            T.autowrap(x)
        self._fill()
        w.update_idletasks()
        x, y = self.button.winfo_rootx(), self.button.winfo_rooty() + self.button.winfo_height()
        w.geometry(f"400x460+{max(0, int(T.unpx(x)))}+{max(0, int(T.unpx(y)) + 6)}")      # geometry מוגדל לפי המסך
        w.transient(self.app.root)
        w.focus_set()

    def _fill(self):
        if self.window is None or not self.window.winfo_exists():
            return
        r = self.result if self.on else None
        text = r["level_he"] if r else "בודק..." if self.on else "האינדיקטור כבוי"
        self.title.configure(text=text, fg=colors(r["level"] if r else None)[0])
        self.why.configure(text="\n".join([f"▲ {x}" for x in r["up"]] + [f"▼ {x}" for x in r["down"]]) if r else "")
        self.note.configure(text="\n".join(r["notes"]) if r else "")
        self.switch.configure(text="כיבוי האינדיקטור" if self.on else "הפעלת האינדיקטור")
        if self.on:
            self.rate_box.pack(fill="x")
        else:
            self.rate_box.pack_forget()
        if r and r.get("rated") is not None:
            self.undo.pack(side="right")
        else:
            self.undo.pack_forget()

    def rate(self, safe):
        self.app.engine.rate_danger(safe)
        self.refresh()

    def answer(self, ok):
        asked = (self.result or {}).get("ask")
        if asked is None:
            return
        self.result = dict(self.result, ask=None)      # לחיצה שנייה לא נרשמת פעמיים
        self._paint()
        self.app.engine.answer_sound(ok, asked)
        self.refresh()

    def toggle(self):
        self.on = not self.on
        self.result = None
        danger_meter.set_enabled(self.app.username, self.on)
        self._paint()
        self._fill()
        self.refresh()
