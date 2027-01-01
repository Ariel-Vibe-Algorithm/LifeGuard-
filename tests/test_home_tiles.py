# -*- coding: utf-8 -*-
"""Home shortcuts at the largest text size: no width cuts a title (CI, 31.12.2026: 9 px of "היסטוריית אירועים")."""
import tkinter as tk
from types import SimpleNamespace

import app_screens
import ui_audit as A
import ui_theme as T


def test_shortcut_titles_are_never_cut(shared_root):
    T.set_scale("xlarge")
    shared_root.geometry("900x900+6000+50")
    shared_root.deiconify()
    home = SimpleNamespace(app=SimpleNamespace(show_screen=None, _open_safety_center=None, _open_history=None))
    try:
        for width in range(620, 330, -5):
            f = tk.Frame(shared_root, width=T.px(width), height=T.px(600), bg=T.BG)
            f.pack_propagate(False)
            f.pack()
            app_screens.HomeScreen._build_shortcuts(home, f)
            for _ in range(12):
                shared_root.update()
            assert A.clipped(f) == [], width
            f.destroy()
    finally:
        T.set_scale("normal")
        shared_root.withdraw()
