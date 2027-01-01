# -*- coding: utf-8 -*-
"""health_ui.py - לוח תקינות מערכת: מה עובד, מה לא, למה זה חשוב ואיך מתקנים."""

import threading
import time
import tkinter as tk

import health_module as H
import ui_theme as T

OVERALL_TEXT = {
    H.OK: ("✅ כל הרכיבים שנבדקו פועלים", T.GREEN),
    H.LIMITED: ("⚠️ פעולה מוגבלת - חלק מהרכיבים לא פועלים במלואם", T.YELLOW),
    H.UNAVAILABLE: ("❗ פונקציות חירום חיוניות לא זמינות - ראה/י פירוט", T.RED),
}


class HealthWindow(tk.Toplevel):
    def __init__(self, master, engine=None, username=None):
        super().__init__(master)
        self.engine = engine
        self.username = username
        self.title("LifeGuard | תקינות מערכת")
        T.place_window(self, 820, 800)
        self.minsize(560, 480)
        self.configure(bg=T.BG)
        self.bind("<F5>", lambda e: self.run_checks())

        T.label(self, "🩺 תקינות מערכת", 20, T.TEXT, bold=True, anchor="e").pack(fill="x", padx=22, pady=(16, 2))
        T.label(self, "כל רכיב נבדק בפועל. 'לא נבדק' = לא הופעל כדי לא להבהיל (סירנה/מצלמה). F5 לבדיקה חוזרת",
                11, T.TEXT_MUTED, anchor="e", wraplength=760).pack(fill="x", padx=22)
        self.overall = T.label(self, "בודק...", 15, T.YELLOW, bold=True, anchor="e", wraplength=760)
        self.overall.pack(fill="x", padx=22, pady=(10, 4))
        bar = tk.Frame(self, bg=T.BG)
        bar.pack(fill="x", padx=18, pady=(0, 6))
        self.rerun_btn = T.big_button(bar, "🔄 בדוק שוב", self.run_checks, size=11)
        self.rerun_btn.pack(side="right")
        self.checked_label = T.label(bar, "", 11, T.TEXT_MUTED)
        self.checked_label.pack(side="right", padx=8)
        outer, self.inner = T.scrollable(self)
        outer.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        outer.bind_all_keys(self)
        T.prepare_window(self, self.destroy)
        self.run_checks()

    def run_checks(self):
        self.rerun_btn.configure(state="disabled", text="⏳ בודק... (עד כ-15 שניות)")
        self.overall.configure(text="בודק את כל הרכיבים...", fg=T.YELLOW)

        # ה-thread רק ממלא את holder; ה-UI thread דוגם אותו. (Tk אינו thread-safe - קריאה ל-after()
        # מ-thread רקע עלולה לזרוק RuntimeError ולהשאיר את המסך תקוע על "בודק...").
        holder = {}

        def _work():
            holder["results"] = H.run_all(self.engine, self.username)
        threading.Thread(target=_work, daemon=True).start()

        def _poll():
            if not self.winfo_exists():
                return
            if "results" in holder:
                self._render(holder["results"])
            else:
                self.after(200, _poll)
        self.after(200, _poll)

    def _render(self, results):
        if not self.winfo_exists():
            return
        for w in self.inner.winfo_children():
            w.destroy()
        overall = H.summarize(results)
        text, color = OVERALL_TEXT[overall]
        self.overall.configure(text=text, fg=color)
        self.checked_label.configure(text="נבדק: " + time.strftime("%H:%M:%S"))
        self.rerun_btn.configure(state="normal", text="🔄 בדוק שוב")
        order = {H.UNAVAILABLE: 0, H.LIMITED: 1, H.NOT_VERIFIED: 2, H.OK: 3}
        for r in sorted(results, key=lambda r: (order.get(r["status"], 9), not r["affects_emergency"])):
            self._render_row(r)

    def _render_row(self, r):
        c, box = T.card(self.inner, padding=12)
        c.pack(fill="x", padx=6, pady=(0, 8))
        head = tk.Frame(box, bg=T.CARD_BG)
        head.pack(fill="x", pady=(0, 2))
        T.chip(head, H.STATUS_LABELS.get(r["status"], r["status"]), r["status"], size=11).pack(side="left")
        T.label(head, r["name"], 14, T.TEXT, T.CARD_BG, bold=True, anchor="e").pack(side="right")
        if r["affects_emergency"] and r["status"] in (H.UNAVAILABLE, H.LIMITED):
            T.label(head, "⚠️ משפיע על חירום", 11, T.RED, T.CARD_BG, bold=True).pack(side="left", padx=8)
        for title, key in (("מה לא עובד", "what"), ("למה זה חשוב", "why"), ("איך מתקנים", "fix")):
            if r.get(key):
                T.label(box, f"{title}: {r[key]}", 11, T.TEXT_SECONDARY if key != "fix" else T.TEXT,
                        T.CARD_BG, anchor="e", wraplength=740).pack(fill="x", pady=1)
        if r.get("detail"):
            T.label(box, r["detail"], 10, T.TEXT_MUTED, T.CARD_BG, anchor="e", wraplength=740).pack(fill="x")
