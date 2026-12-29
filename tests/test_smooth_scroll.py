# -*- coding: utf-8 -*-
"""ui_theme.ScrollView: wheel scrolling glides to its target, stays in range, and one listener serves every area."""
import time
import tkinter as tk

import pytest

import ui_theme as T


@pytest.fixture
def area(shared_root, monkeypatch):
    monkeypatch.setattr(T, "REDUCED_MOTION", False)
    win = tk.Toplevel(shared_root)
    win.geometry("300x200")
    outer, inner = T.scrollable(win, bg="#ffffff")
    outer.pack(fill="both", expand=True)
    rows = [tk.Label(inner, text=f"row {i}", height=2) for i in range(60)]
    for row in rows:
        row.pack(fill="x")
    pump(win, 0.2)
    yield win, outer.canvas, inner, rows
    win.destroy()


def pump(w, seconds):
    end = time.time() + seconds
    while time.time() < end:
        w.update()
        time.sleep(0.002)


def offset(view):
    return -view.inner.winfo_y()


def test_one_notch_glides_in_steps(area):
    win, view, inner, rows = area
    rows[2].event_generate("<MouseWheel>", delta=-120)
    seen, end = [0], time.time() + 0.6
    while time.time() < end:
        win.update()
        if offset(view) != seen[-1]:
            seen.append(offset(view))
        time.sleep(0.002)
    assert seen == sorted(seen)
    assert len(seen) >= 5                                   # a glide, not one jump
    assert seen[-1] == T.px(T.ScrollView.NOTCH)


def test_fast_notches_add_up_and_stop_at_the_ends(area):
    win, view, inner, rows = area
    for _ in range(3):
        view.wheel(-120)
    pump(win, 0.7)
    assert offset(view) == 3 * T.px(T.ScrollView.NOTCH)
    for _ in range(100):
        view.wheel(-120)
    pump(win, 0.9)
    assert offset(view) == inner.winfo_height() - view.winfo_height()
    assert view.yview()[1] == 1.0
    view.yview_moveto(0)
    assert view.yview()[0] == 0.0
    view.wheel(120)
    pump(win, 0.2)
    assert offset(view) == 0


def test_small_touchpad_steps_are_not_lost(area):
    win, view, inner, rows = area
    for _ in range(12):
        view.wheel(-10)                                     # int(delta / 120) used to turn these into 0
    pump(win, 0.05)
    assert offset(view) == pytest.approx(T.px(T.ScrollView.NOTCH), abs=1)


def test_every_move_is_painted_before_the_next_one(area, monkeypatch):
    """Several moves before one paint left smeared copies of the content on the screen (fast touchpad, busy computer)."""
    win, view, inner, rows = area
    log, real_paint, real_move = [], T._paint_now, view._move

    def move(pos):
        before = view._pos
        real_move(pos)
        if view._pos != before:
            log.append("move")
    monkeypatch.setattr(view, "_move", move)
    monkeypatch.setattr(T, "_paint_now", lambda w: (log.append("paint"), real_paint(w)))
    for _ in range(40):
        view.wheel(-10)                                     # touchpad: many small events in a row
        view.wheel(-10)
        pump(win, 0.004)
    for f in (0.1, 0.2, 0.3, 0.4):
        view.yview("moveto", str(f))                        # dragging the bar
    pump(win, 0.1)
    assert log.count("move") >= 10
    assert "move,move" not in ",".join(log) and log[-1] == "paint"
    assert view.yview()[0] == pytest.approx(0.4, abs=0.01)


def test_reduced_motion_jumps_straight(area, monkeypatch):
    win, view, inner, rows = area
    monkeypatch.setattr(T, "REDUCED_MOTION", True)
    view.wheel(-120)
    pump(win, 0.05)
    assert offset(view) == T.px(T.ScrollView.NOTCH)


def test_shorter_content_pulls_the_position_back(area):
    win, view, inner, rows = area
    view.yview_moveto(1.0)
    win.update()
    for row in rows[3:]:
        row.destroy()
    pump(win, 0.2)
    assert offset(view) == 0 and view.yview() == (0.0, 1.0)
    assert view.wheel(-120) is False


def test_only_the_area_under_the_pointer_scrolls(area):
    win, view, inner, rows = area
    second = tk.Toplevel(win)
    second.geometry("300x200")
    other, other_inner = T.scrollable(second, bg="#ffffff")
    other.pack(fill="both", expand=True)
    for i in range(60):
        tk.Label(other_inner, text=str(i), height=2).pack()
    long_text = tk.Text(inner, height=3)
    long_text.insert("1.0", "line\n" * 50)
    long_text.pack(before=rows[0])
    pump(win, 0.2)
    other_inner.winfo_children()[0].event_generate("<MouseWheel>", delta=-120)
    long_text.event_generate("<MouseWheel>", delta=-120)    # scrolls its own lines, not the page
    pump(win, 0.4)
    assert offset(other.canvas) > 0 and offset(view) == 0


def test_closing_a_window_mid_glide_is_quiet(area):
    win, view, inner, rows = area
    errors = []
    root = win._root()
    root.report_callback_exception, old = (lambda *a: errors.append(a)), root.report_callback_exception
    try:
        view.wheel(-120)
        win.destroy()
        pump(root, 0.1)
    finally:
        root.report_callback_exception = old
    assert errors == []
