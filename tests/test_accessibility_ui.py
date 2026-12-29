# -*- coding: utf-8 -*-
"""
נגישות של הממשק האמיתי (WCAG 2.2 AA, עד כמה ש-Tk מאפשר): מקלדת, פוקוס, ניגודיות, טקסט גדול וניגודיות גבוהה.
הבדיקות עוברות על הרכיבים החיים (tests/ui_audit.py), לא על רשימת צבעים.
"""
import time
import tkinter as tk

import pytest

import appearance
import ui_audit as A
import ui_icons
import ui_theme as T
from test_ui_navigation import app  # noqa: F401 - the fixture that builds the real app

PASSWORD = "StrongPass!2026"
SCREENS = ("home", "map", "first_aid", "community", "circle", "profile")


def _pump(root, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


@pytest.fixture
def shown(shared_root):
    """The window really on the screen (Tab skips hidden widgets), but outside the visible desktop."""
    shared_root.geometry("1400x860+6000+100")
    shared_root.deiconify()
    _pump(shared_root, 0.1)
    yield shared_root
    shared_root.withdraw()


@pytest.fixture
def look(monkeypatch, request, temp_env):
    """(theme, high contrast, text size) before the app is built; back to the default afterwards."""
    theme, contrast, scale = request.param
    T.set_high_contrast(contrast)
    T.apply_theme(theme)
    T.set_scale(scale)
    appearance.save_appearance(None, theme=theme, high_contrast="1" if contrast else "0", text_scale=scale)
    appearance.save_appearance("tester", theme=theme, high_contrast="1" if contrast else "0", text_scale=scale)
    yield theme, contrast, scale
    T.set_high_contrast(False)
    T.apply_theme("light")
    T.set_scale("normal")


def _windows(a, root):
    """The secondary windows, opened one by one: (name, window)."""
    import main
    openers = {
        "timer": lambda: main.SafetyTimerDialog(root, a.engine),
        "quit": lambda: main.AccountPasswordDialog(root, a.engine, lambda: None),
        "feedback": lambda: main.FeedbackWindow(root, a.engine),
        "danger": lambda: (a.screens["home"].danger_meter.open(), a.screens["home"].danger_meter.window)[1],
        "safety": lambda: (a._open_safety_center(), a._windows["safety"])[1],
        "settings": lambda: _settings(a, root),
    }
    for name, opener in openers.items():
        win = opener()
        _pump(root, 0.35)
        yield name, win
        if win.winfo_exists():
            win.destroy()
        _pump(root, 0.05)


def _settings(a, root):
    import main
    win = main.SettingsWindow(root, a.engine, a.username)
    win.gate_password_var.set(PASSWORD)
    win._try_unlock()
    return win


# ------------------------------------------------------------------ contrast and clipping on the real screens
LOOKS = [("light", False, "normal"), ("dark", False, "normal"), ("light", True, "normal"), ("dark", True, "normal"),
         ("light", False, "xlarge")]


@pytest.mark.parametrize("look", LOOKS, indirect=True, ids=lambda v: "-".join(map(str, v)))
def test_every_screen_passes_contrast_keyboard_and_clipping(look, shown, app):
    a, root = app
    problems = []

    def check(name, win):
        for fn in (A.contrast_problems, A.mouse_only, A.unreachable, A.clipped, A.small_targets):
            problems.extend(f"{name}: {fn.__name__}: {p}" for p in fn(win))
    for key in SCREENS:
        a.show_screen(key)
        _pump(root, 0.35)
        check(key, root)
    a.show_screen("home")
    for name, win in _windows(a, root):
        check(name, win)
    assert not problems, "\n".join(problems[:40])


@pytest.mark.parametrize("look", [("light", False, "normal"), ("light", False, "xlarge")], indirect=True,
                         ids=["normal", "xlarge"])
def test_login_and_registration(look, shown):
    from login_ui import LoginWindow
    root = shown
    root.geometry("600x800+6000+100")
    lw = LoginWindow(root, lambda *a: None)
    try:
        for tab in ("login", "register"):
            lw.tabs.select(tab)
            _pump(root, 0.4)
            for fn in (A.contrast_problems, A.mouse_only, A.unreachable, A.clipped):
                assert fn(root) == [], (tab, fn.__name__)
    finally:
        lw.container.destroy()


# ------------------------------------------------------------------ keyboard
def test_tab_goes_from_right_to_left(shown, app):
    a, root = app
    for key in SCREENS:
        a.show_screen(key)
        _pump(root, 0.3)
        assert A.order_problems(root) == [], key


def test_nav_bar_works_with_the_keyboard(shown, app):
    a, root = app
    _pump(root, 0.3)
    order = A.tab_order(root)
    nav = [order.index(a.nav_buttons[k]) for k in SCREENS]
    assert nav == list(range(nav[0], nav[0] + 6))                       # בית -> ... -> פרופיל, one after the other
    root.focus_force()
    a.nav_buttons["profile"].focus_set()
    _pump(root, 0.1)
    a.nav_buttons["profile"].event_generate("<Return>")
    _pump(root, 0.1)
    assert a.current_screen == "profile"


def test_focused_item_scrolls_into_view(shown, app):
    a, root = app
    a.show_screen("profile")
    _pump(root, 0.3)
    root.focus_force()
    last = [w for w in A.tab_order(root) if str(w).startswith(str(a.screens["profile"]))][-1]
    last.focus_set()
    _pump(root, 0.5)
    view = last.master
    while not isinstance(view, T.ScrollView):
        view = view.master
    top = last.winfo_rooty() - view.winfo_rooty()
    assert root.focus_get() is last
    assert 0 <= top and top + last.winfo_height() <= view.winfo_height() + 2


def test_text_box_does_not_trap_the_tab_key(shown):
    win = tk.Toplevel(shown)
    win.geometry("300x200+6000+100")
    box, after = tk.Text(win, height=2), T.big_button(win, "אחרי", lambda: None)
    box.pack()
    after.pack()
    _pump(shown, 0.2)
    box.focus_force()
    _pump(shown, 0.05)
    box.event_generate("<Tab>")
    _pump(shown, 0.05)
    assert box.get("1.0", "end").strip("\n") == "" and win.focus_get() is after
    win.destroy()


def test_enter_and_space_activate_once_and_never_when_disabled(shown):
    hits = []
    for make in (lambda: T.big_button(shown, "כן", lambda: hits.append(1)),
                 lambda: tk.Button(shown, text="כן", command=lambda: hits.append(1))):
        b = make()
        b.pack()
        _pump(shown, 0.1)
        b.focus_force()
        b.event_generate("<Return>")
        _pump(shown, 0.05)
        assert hits == [1]
        b.configure(state="disabled")
        b.event_generate("<Return>")
        b.event_generate("<space>")
        _pump(shown, 0.05)
        assert hits == [1]
        hits.clear()
        b.destroy()


def test_focus_is_visible_on_every_kind_of_control(shown):
    """The picture of the control must really change when it gets the focus."""
    win = tk.Toplevel(shown)
    win.geometry("400x500+6000+100")
    var, flag = tk.StringVar(value="a"), tk.BooleanVar()
    drawn = [T.big_button(win, "כפתור", lambda: None), T.primary_button(win, "ראשי", lambda: None),
             T.NavItem(win, "home", "בית", lambda: None)]
    ringed = [tk.Entry(win), tk.Text(win, height=1), tk.Checkbutton(win, text="סימון", variable=flag),
              tk.Radiobutton(win, text="בחירה", variable=var, value="b"), T.choice(win, var, ("a", "b")),
              tk.Button(win, text="רגיל")]
    canvases = [T.Segmented(win, [("a", "אחת"), ("b", "שתיים")], var), T.Toggle(win, flag)]
    for w in drawn + ringed + canvases:
        w.pack()
    _pump(shown, 0.3)
    for w in drawn + ringed + canvases:
        shown.focus_force()
        _pump(shown, 0.05)
        before = _state(w)
        w.focus_force()
        _pump(shown, 0.1)
        assert _state(w) != before or _has_ring(w), w
    win.destroy()


def _state(w):
    if w.winfo_class() == "Canvas":
        return [(w.type(i), w.coords(i), [w.itemcget(i, k) for k in (("image",) if w.type(i) == "image" else
                                                                    ("fill", "outline") if w.type(i) != "text" else
                                                                    ("fill",))]) for i in w.find_all()]
    image = str(w.cget("image")) if w.winfo_class() in A.TEXT_CLASSES else ""
    return image, str(w.cget("highlightthickness")), str(w.cget("highlightbackground"))


def _has_ring(w):
    """A Tk ring: drawn by Tk itself in highlightcolor while the control has the focus."""
    return (int(str(w.cget("highlightthickness"))) > 0
            and T.contrast(str(w.cget("highlightcolor")), str(w.master.cget("bg"))) >= 3)


# ------------------------------------------------------------------ secondary windows
def test_focus_enters_a_window_and_returns(shown, app):
    a, root = app
    root.focus_force()
    opener = a.nav_buttons["home"]
    opener.focus_set()
    _pump(root, 0.1)
    import main
    win = main.SafetyTimerDialog(root, a.engine)
    _pump(root, 0.4)
    assert root.focus_get() is not None and root.focus_get().winfo_toplevel() is win
    win.event_generate("<Escape>")
    root.focus_set()                    # Windows may activate the bare main window: the opener must still get it back
    _pump(root, 0.3)
    assert not win.winfo_exists()
    # focus_get() is None while another program is in front (shared desktop): then ask what this window will focus
    assert (root.focus_get() or root.focus_lastfor()) is opener


def test_escape_never_dismisses_the_emergency_question(shown, app):
    a, root = app
    answers = []
    a.engine.wellness.pending = {"x": 1}
    a._ask_wellness("זוהתה נפילה", time.time() + 40, answers.append)
    _pump(root, 0.4)
    win = a._wellness_window
    assert root.focus_get() is win                    # not on a button: typing in progress must not answer it
    win.event_generate("<Escape>")
    win.event_generate("<Return>")
    win.event_generate("<space>")
    _pump(root, 0.2)
    assert win.winfo_exists() and answers == []
    assert len([w for w in A.tab_order(win) if w.winfo_class() == "Button"]) == 2
    a.engine.wellness.pending = None
    win.destroy()


def test_dialog_that_grows_stays_on_the_screen(shown):
    win = tk.Toplevel(shown)
    body = T.dialog(win, 420, close=win.destroy)
    T.label(body, "שלום").pack()
    _pump(shown, 0.3)
    for _ in range(9):
        T.big_button(body, "עוד", lambda: None).pack()
    _pump(shown, 0.4)
    assert win.winfo_y() + win.winfo_height() <= T.px(win.winfo_screenheight())
    win.destroy()


# ------------------------------------------------------------------ settings
def test_high_contrast_and_text_size_are_saved(temp_env, monkeypatch):
    monkeypatch.setattr(T, "windows_high_contrast", lambda: False)
    assert appearance.load_high_contrast("tester") is None
    appearance.save_appearance("tester", high_contrast="1", text_scale="xlarge")
    try:
        appearance.apply("tester")
        assert T.HIGH_CONTRAST and T.get_scale() == 1.5
        appearance.save_appearance("tester", high_contrast="0", text_scale="normal")
        appearance.apply("tester")
        assert not T.HIGH_CONTRAST and T.get_scale() == 1.0
    finally:
        T.set_high_contrast(False)
        T.apply_theme("light")
        T.set_scale("normal")


def test_high_contrast_reaches_seven_to_one():
    try:
        for theme in ("light", "dark"):
            T.set_high_contrast(True)
            T.apply_theme(theme)
            for fg in ("TEXT", "TEXT_SECONDARY", "TEXT_MUTED", "LINK"):
                for bg in ("BG", "CARD_BG", "CARD_BG_ALT"):
                    assert T.contrast(getattr(T, fg), getattr(T, bg)) >= 7, (theme, fg, bg)
    finally:
        T.set_high_contrast(False)
        T.apply_theme("light")


# ------------------------------------------------------------------ icons
def test_icons_fall_back_to_the_emoji_without_the_windows_fonts(shared_root, monkeypatch):
    monkeypatch.setattr(ui_icons, "has_icon", lambda name: False)
    monkeypatch.setattr(T, "has_icon", lambda name: False)
    lab = tk.Label(shared_root, text="⚙️ הגדרות")
    assert "הגדרות" in T.plain(lab.cget("text")) and "⚙" in lab.cget("text")
    lab.destroy()


def test_read_only_text_keeps_hebrew_order_and_is_keyboard_scrollable(shown):
    box = tk.Text(shown, height=3, width=30, state="disabled")
    append = T.rtl_text(box)
    box.pack()
    append("שורה ראשונה: עם LifeGuard בסוף, ועוד מילים כדי שתישבר לכמה שורות.\nℹ️ שורה עם סמל.")
    _pump(shown, 0.2)
    lines = [ln for ln in box.get("1.0", "end").split("\n") if ln.strip()]
    assert len(lines) > 2 and all("\u202b" in ln for ln in lines)       # every drawn line carries its own direction
    assert str(box.cget("state")) == "disabled" and box in A.tab_order(shown)
    box.destroy()
