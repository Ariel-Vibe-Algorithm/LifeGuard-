# -*- coding: utf-8 -*-
"""
Accessibility checks over real Tk widgets (WCAG 2.2 AA as far as Tk allows). Helper module, not a test:
each function walks a live widget tree and returns a list of readable problems, empty when all is well.
"""
import tkinter as tk
from tkinter import font as tkfont

import ui_theme as T

TEXT_CLASSES = {"Label", "Button", "Checkbutton", "Radiobutton", "Menubutton"}
FIELD_CLASSES = {"Entry", "Spinbox", "Text", "Listbox"}


def walk(widget, visible=True):
    """Every widget below `widget` in the same window. visible=True: only what is mapped on the screen."""
    for child in widget.winfo_children():
        if isinstance(child, (tk.Toplevel, tk.Menu)) or (visible and not child.winfo_viewable()):
            continue
        yield child
        yield from walk(child, visible)


def text_of(widget):
    try:
        return " ".join(T.plain(str(widget.cget("text"))).split())
    except tk.TclError:
        return ""


def name_of(widget):
    return f"{widget.winfo_class()} {text_of(widget)[:40]!r}"


def _parent_bg(widget):
    try:
        return str(widget.master.cget("bg"))
    except (tk.TclError, AttributeError):
        return T.BG


def _is_large(widget):
    """WCAG "large text": 18pt and up, or 14pt bold."""
    f = tkfont.Font(root=widget, font=widget.cget("font")).actual()
    return abs(f["size"]) >= 18 or (abs(f["size"]) >= 14 and f["weight"] == "bold")


def contrast_problems(window):
    """Text 4.5:1 (large text 3:1), and 3:1 for the border of a field and for the focus ring."""
    bad = []
    for w in walk(window):
        cls = w.winfo_class()
        if str(w.cget("compound")) == "center" and str(w.cget("image")) if cls in TEXT_CLASSES else False:
            if not getattr(w, "_lg_pill", False):
                continue                                    # a letter drawn over a picture: its bg is not what is behind it
        if cls in TEXT_CLASSES and text_of(w) and str(w.cget("state")) != "disabled":
            ratio, need = T.contrast(str(w.cget("fg")), str(w.cget("bg"))), 3.0 if _is_large(w) else 4.5
            if ratio < need:
                bad.append(f"text {ratio:.2f} < {need}: {name_of(w)} {w.cget('fg')} on {w.cget('bg')}")
        if cls in FIELD_CLASSES:
            ratio = T.contrast(str(w.cget("fg")), str(w.cget("bg")))
            if ratio < 4.5:
                bad.append(f"field text {ratio:.2f}: {cls}")
            box = w
            if int(float(str(w.cget("highlightthickness")))) == 0:      # a composite field: its frame draws the border
                box = w.master
            if str(w.cget("state")) != "disabled" and int(float(str(box.cget("highlightthickness")))) > 0:
                edge = T.contrast(str(box.cget("highlightbackground")), _parent_bg(box))
                edge = max(edge, T.contrast(str(box.cget("highlightcolor")), _parent_bg(box))
                           if window.focus_get() is w else 0)
                if edge < 3.0:
                    bad.append(f"field border {edge:.2f}: {cls} on {_parent_bg(box)}")
            elif str(w.cget("state")) != "disabled":
                bad.append(f"field without a border: {cls}")
        if can_focus(w) and not getattr(w, "_lg_pill", False) and cls != "Canvas":
            ring = w if int(float(str(w.cget("highlightthickness")))) > 0 else w.master
            ratio = T.contrast(str(ring.cget("highlightcolor")), _parent_bg(ring))
            if ratio < 3.0:
                bad.append(f"focus ring {ratio:.2f}: {name_of(w)}")
    return bad


def can_focus(widget):
    """Would the Tab key stop here? (Tk's own rule.)"""
    try:
        if not widget.tk.call("info", "commands", "::tk::FocusOK"):       # loading it again would undo our tab order
            widget.tk.call("auto_load", "tk_focusNext")
        return bool(widget.tk.getboolean(widget.tk.call("tk::FocusOK", widget._w)))
    except tk.TclError:
        return False


def mouse_only(window):
    """Widgets that react to a click but have no keyboard way to do the same."""
    bad = []
    for w in walk(window):
        if "<Button-1>" not in w.bind() and "<ButtonPress-1>" not in w.bind():
            continue
        if w.winfo_class() in FIELD_CLASSES or can_focus(w) or getattr(w, "_lg_click_for", None) is not None:
            continue
        if w.winfo_class() == "Button" and str(w.cget("state")) == "disabled":
            continue
        bad.append(name_of(w))
    return bad


def tab_order(window, limit=400):
    """The widgets the Tab key visits, from the top of the window, one full round."""
    out, w = [], window.tk_focusNext()
    while w is not None and w not in out and len(out) < limit:
        out.append(w)
        w = w.tk_focusNext()
    return out


def unreachable(window):
    visited = set(map(str, tab_order(window)))
    return [name_of(w) for w in walk(window)
            if w.winfo_class() in ("Button", "Checkbutton", "Radiobutton", "Menubutton", "Entry", "Spinbox")
            and str(w.cget("state")) not in ("disabled", "readonly") and str(w) not in visited]


def order_problems(window):
    """Two stops on the same line of the same group must go from right to left; lines go from top to bottom."""
    bad, order = [], [w for w in tab_order(window) if w is not window]
    for a, b in zip(order, order[1:]):
        if a.master is not b.master:
            continue
        ya, yb, ha, hb = a.winfo_rooty(), b.winfo_rooty(), a.winfo_height(), b.winfo_height()
        same_line = min(ya + ha, yb + hb) - max(ya, yb) > 0.5 * min(ha, hb)
        if (same_line and b.winfo_rootx() > a.winfo_rootx()) or (not same_line and yb < ya):
            bad.append(f"{name_of(a)} -> {name_of(b)}")
    return bad


def clipped(window, slack=3):
    """Text widgets that got less room than they need, or that stick out of their container."""
    bad = []
    for w in walk(window):
        if w.winfo_class() not in TEXT_CLASSES or not (text_of(w) or getattr(w, "_lg_pill", False)):
            continue
        dw, dh = w.winfo_reqwidth() - w.winfo_width(), w.winfo_reqheight() - w.winfo_height()
        p = w.master
        out = max(-w.winfo_x(), w.winfo_x() + w.winfo_width() - p.winfo_width())
        if dw > slack or dh > slack or out > slack:
            bad.append(f"{name_of(w)} missing {max(dw, 0)}x{max(dh, 0)}px, out by {max(out, 0)}px")
    return bad


def small_targets(window, least=24):
    """Click targets below the WCAG 2.2 AA minimum (24 logical px); the design goal for buttons is 44."""
    return [f"{name_of(w)} {T.unpx(w.winfo_width())}x{T.unpx(w.winfo_height())}" for w in walk(window)
            if w.winfo_class() in ("Button", "Checkbutton", "Radiobutton", "Menubutton")
            and min(T.unpx(w.winfo_width()), T.unpx(w.winfo_height())) < least]
