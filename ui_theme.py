# -*- coding: utf-8 -*-
"""
ui_theme.py
מערכת העיצוב של LifeGuard ל-Windows (Tk): טורקיז "ים רגוע", לבן ואדום ל-SOS בלבד - לפי design/tokens.json ו-DESIGN_SYSTEM_HE.md.

מה יש כאן, לפי הסדר:
1. חדות במסכי DPI גבוה (enable_dpi_awareness / px): בלי מודעות DPI, Windows מותח את כל החלון כתמונה (פי 2.5 במסך
   4K ב-250%) - טקסט מטושטש ועיגולים משוננים (נמדד). התהליך מוצהר DPI-aware *לפני* יצירת Tk, הגופנים (בנקודות)
   מתחדדים דרך "tk scaling", וכל מידה בפיקסלים (padx, pady, bd, highlightthickness, width/height של Frame/Canvas,
   מחרוזות geometry, place x/y) מוכפלת במקדם ה-DPI במקום אחד (_install_px). רוחב/גובה של Label/Button/Entry/Text
   הם *תווים* ולא מוכפלים. גופנים לא מוכפלים פעמיים. LIFEGUARD_DPI_AWARE=0 מבטל; LIFEGUARD_DPI_SCALE=2.5 מאלץ מקדם.
2. כיווניות (RTL) לכל טקסט עברי ב-Label/Button/Canvas (נבדק בצילומי מסך - ראו docstrings).
3. ערכות צבע: בהירה וכהה אמיתית (apply_theme: light / dark / system = AppsUseLightTheme ברישום של Windows).
   ההחלפה נכנסת לתוקף מלא בהפעלה הבאה (הווידג'טים נבנים עם הצבעים פעם אחת).
4. גרפיקה חדה: כרטיסים, צללים, כפתורים, צ'יפים, כפתור ה-SOS, מתג ובקר מקטעים מצוירים כתמונות Pillow
   (דגימת-יתר פי 4 והקטנה, במקדם ה-DPI האמיתי, במטמון לפי גודל/צבע) - במקום פוליגונים משוננים של Tk.

נגישות: ניגודיות 4.5:1 לטקסט (הטוקנים נבדקו), טבעת פוקוס בכל רכיב לחיץ, Enter/רווח מפעילים, גודל טקסט
(set_scale) נפרד ממקדם ה-DPI, ו"הפחתת תנועה" (REDUCED_MOTION) מבטלת אנימציות. אין שום אנימציה במסלול ה-SOS.
מסך ה-SOS משתמש באותה פלטה של מסך הבית; מצב החירום מסומן בפס ובתג אדום. EMERGENCY_* נשמרו לתאימות בלבד.
"""

import math
import os
import re
import sys
import time
import weakref
import tkinter as tk
from collections import OrderedDict

from ui_icons import EMOJI_ICONS, has_icon, icon_mask

# =====================================================================================
# 1. DPI: חדות אמיתית במסכים עם הגדלת תצוגה
# =====================================================================================
_dpi = 1.0          # פיקסלים פיזיים לכל פיקסל "לוגי" (96 DPI). 1.0 = בלי שינוי (בדיקות, מסך 100%)


def _system_dpi():
    try:
        import ctypes
        try:
            return int(ctypes.windll.user32.GetDpiForSystem())
        except (AttributeError, OSError):
            hdc = ctypes.windll.user32.GetDC(0)
            try:
                return int(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))    # LOGPIXELSX
            finally:
                ctypes.windll.user32.ReleaseDC(0, hdc)
    except Exception:  # noqa: BLE001
        return 96


def enable_dpi_awareness():
    """
    לקרוא *לפני* tk.Tk() (main.main). מצהיר על התהליך כ-DPI aware (Per-Monitor, ואם לא - System), ומחשב את
    המקדם = DPI אמיתי / 96. מחזיר את המקדם. LIFEGUARD_DPI_AWARE=0 - בלי שינוי (Windows ימתח את החלון כמו קודם).
    """
    global _dpi
    if os.environ.get("LIFEGUARD_DPI_AWARE", "1") == "0":
        _dpi = 1.0
        return _dpi
    aware = False
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                hr = ctypes.windll.shcore.SetProcessDpiAwareness(2)          # PROCESS_PER_MONITOR_DPI_AWARE
                if hr in (0, -2147024891):                                     # S_OK / E_ACCESSDENIED (כבר הוגדר)
                    aware = True
                else:
                    aware = ctypes.windll.shcore.SetProcessDpiAwareness(1) in (0, -2147024891)
            except (AttributeError, OSError):
                aware = bool(ctypes.windll.user32.SetProcessDPIAware())
        except Exception:  # noqa: BLE001
            aware = False
    forced = os.environ.get("LIFEGUARD_DPI_SCALE")
    if forced:
        try:
            _dpi = max(0.5, min(4.0, float(forced)))
        except ValueError:
            _dpi = 1.0
    elif aware:
        _dpi = max(1.0, _system_dpi() / 96.0)
    return _dpi


def set_dpi_factor(f):
    """לבדיקות: מקדם DPI מאולץ בלי לגעת במערכת."""
    global _dpi
    _dpi = float(f)


def dpi_factor():
    return _dpi


def px(n):
    """מידה לוגית (פיקסלים ב-96 DPI) -> פיקסלים פיזיים. מחרוזות ("2m") ו-0 לא משתנים."""
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        return n
    if n == 0 or _dpi == 1.0:
        return n if isinstance(n, int) else int(round(n))
    v = int(round(n * _dpi))
    return v if v else (1 if n > 0 else -1)


def unpx(n):
    """פיקסלים פיזיים -> לוגיים (לקוד שמודד winfo_width ומחזיר מידה לאפשרות שתוכפל שוב)."""
    return int(round(n / _dpi)) if _dpi != 1.0 else int(n)


_PX_ALWAYS = {"padx", "pady", "bd", "borderwidth", "highlightthickness", "insertwidth", "selectborderwidth",
              "insertborderwidth", "activeborderwidth", "sliderlength", "length", "spacing1", "spacing2",
              "spacing3", "elementborderwidth"}
# רק כאן width/height הם פיקסלים. ב-Label/Button/Entry/Text/Listbox/Spinbox/Checkbutton הם תווים/שורות.
_PX_SIZE_WIDGETS = {"frame", "canvas", "toplevel", "labelframe", "message", "scrollbar", "scale",
                    "ttk::frame", "ttk::labelframe", "ttk::progressbar"}
_GEOM_PAD = {"padx", "pady", "ipadx", "ipady"}
_PLACE_PX = {"x", "y", "width", "height"}


def _scale_val(v):
    if isinstance(v, (tuple, list)):
        return type(v)(px(x) for x in v)
    if isinstance(v, str):
        parts = v.split()
        if parts and all(p.lstrip("-").isdigit() for p in parts):
            return " ".join(str(px(int(p))) for p in parts)
        return v
    return px(v)


def _scale_opts(widget_name, opts, keys=None):
    if not opts or _dpi == 1.0:
        return opts
    out = dict(opts)
    sized = widget_name in _PX_SIZE_WIDGETS
    for k, v in opts.items():
        kk = k[:-1] if k.endswith("_") else k
        if keys is not None:
            hit = kk in keys
        else:
            hit = kk in _PX_ALWAYS or (sized and kk in ("width", "height"))
        if hit and v is not None:
            out[k] = _scale_val(v)
    return out


def _scale_geometry(spec):
    if not isinstance(spec, str) or _dpi == 1.0:
        return spec
    m = re.fullmatch(r"(?:(\d+)x(\d+))?(?:([+-])(-?\d+)([+-])(-?\d+))?", spec.strip())
    if not m:
        return spec
    w, h, sx, x, sy, y = m.groups()
    out = f"{px(int(w))}x{px(int(h))}" if w else ""
    if sx:
        out += f"{sx}{px(int(x))}{sy}{px(int(y))}"
    return out


_raw_configure = tk.Misc.configure          # בלי הכפלת DPI - לערכים שכבר נמדדו בפיקסלים פיזיים
_tk_roots = weakref.WeakSet()


def raw_configure(widget, **kw):
    return _raw_configure(widget, **kw)


def _install_px():
    if getattr(tk, "_lg_px", False):
        return
    tk._lg_px = True
    orig_bw = tk.BaseWidget.__init__

    def bw_init(self, master, widgetName, cnf={}, kw={}, extra=()):   # noqa: B006 - חתימת tkinter
        if _dpi != 1.0:
            cnf = _scale_opts(widgetName, cnf) if isinstance(cnf, dict) else cnf
            kw = _scale_opts(widgetName, kw)
        orig_bw(self, master, widgetName, cnf, kw, extra)
    tk.BaseWidget.__init__ = bw_init

    orig_conf = tk.Misc.configure

    def configure(self, cnf=None, **kw):
        if _dpi != 1.0 and (isinstance(cnf, dict) or kw):
            name = getattr(self, "widgetName", "toplevel")
            if isinstance(cnf, dict):
                cnf = _scale_opts(name, cnf)
            kw = _scale_opts(name, kw)
        return orig_conf(self, cnf, **kw)
    tk.Misc.configure = tk.Misc.config = configure

    def geom(orig, keys):
        def f(self, cnf={}, **kw):   # noqa: B006
            if _dpi != 1.0:
                cnf = _scale_opts("", cnf, keys) if isinstance(cnf, dict) else cnf
                kw = _scale_opts("", kw, keys)
            return orig(self, cnf, **kw)
        return f
    tk.Pack.pack = tk.Pack.pack_configure = geom(tk.Pack.pack_configure, _GEOM_PAD)
    tk.Grid.grid = tk.Grid.grid_configure = geom(tk.Grid.grid_configure, _GEOM_PAD)
    tk.Place.place = tk.Place.place_configure = geom(tk.Place.place_configure, _PLACE_PX)

    orig_geo = tk.Wm.wm_geometry
    globals()["_raw_geometry"] = orig_geo

    def wm_geometry(self, newGeometry=None):
        return orig_geo(self, _scale_geometry(newGeometry) if newGeometry else newGeometry)
    tk.Wm.wm_geometry = tk.Wm.geometry = wm_geometry

    for name in ("wm_minsize", "wm_maxsize"):
        orig = getattr(tk.Wm, name)

        def sized(self, width=None, height=None, _o=orig):
            if width is not None and height is not None:
                return _o(self, px(width), px(height))
            return _o(self, width, height)
        setattr(tk.Wm, name, sized)
        setattr(tk.Wm, name[3:], sized)

    # המסך בפיקסלים לוגיים - קוד שמחשב "min(1280, רוחב המסך)" נשאר עקבי עם המידות הלוגיות
    osw, osh = tk.Misc.winfo_screenwidth, tk.Misc.winfo_screenheight
    tk.Misc.winfo_screenwidth = lambda self: unpx(osw(self))
    tk.Misc.winfo_screenheight = lambda self: unpx(osh(self))

    orig_tk = tk.Tk.__init__

    def tk_init(self, *a, **k):
        orig_tk(self, *a, **k)
        if _dpi != 1.0:
            try:
                self.tk.call("tk", "scaling", _dpi * 96.0 / 72.0)      # נקודות -> פיקסלים פיזיים: גופן חד
            except tk.TclError:
                pass
        _tk_roots.add(self)
        try:
            style_root(self)
        except Exception:  # noqa: BLE001 - עיצוב לא מפיל הפעלה
            pass
    tk.Tk.__init__ = tk_init


_install_px()

# =====================================================================================
# 2. כיווניות (RTL) לכל הטקסט העברי
# =====================================================================================
# Tk מציג כל שורה בכיוון בסיס משמאל-לימין: פיסוק בסוף משפט עברי קופץ להתחלה ("?הכל בסדר",
# ".זוהתה נפילה"), וטקסט מעורב עם LifeGuard/SOS מתסדר הפוך. הטמעת RTL (RLE...PDF) סביב כל שורה
# מתקנת את כל המקרים (נבדק בצילומי מסך). מותקן פעם אחת לכל הווידג'טים; cget מחזיר טקסט נקי.
_RLE, _PDF = "‫", "‬"
_HEB = re.compile("[֐-׿]")


def _is_symbol(ch):
    """תו שה-Tk מצייר בגופן אחר (אמוג'י / סמלים): שם הוא שובר את השורה לחלקים נפרדים."""
    cp = ord(ch)
    return 0x2190 <= cp <= 0x2BFF or cp >= 0x1F000 or cp in (0x2139, 0xFE0F, 0x200D, 0x20E3)


def _embed(part):
    """RLE...PDF. חלק שמתחיל בסוגר מקבל גם RLM: בלעדיו "(... ראה DEPLOY)" הוצג עם סוגריים הפוכים (נמדד)."""
    return _RLE + (RLM if part.lstrip()[:1] in ("(", "[", "{") else "") + part + _PDF


def _rtl_line(line):
    """
    באג (נמדד בצילומי מסך): Tk ב-Windows מצייר שורה בחלקים בכל מקום שבו הוא מחליף גופן (אמוג'י כמו ⚠️ 📍),
    מסדר את החלקים משמאל לימין לפי סדר הטקסט, ומחיל כיוון RTL על כל חלק בנפרד - וסימן ה-RLE חל רק על החלק
    הראשון. לכן "⚠️ תל אביב | מיקום IP ..." הוצג בסדר מילים הפוך. הפתרון: מחלקים לחלקי טקסט/סמלים, מסדרים
    אותם בסדר התצוגה (מימין לשמאל = הפוך), ועוטפים כל חלק טקסט ב-RLE...PDF משלו.
    """
    if not any(_is_symbol(c) for c in line):
        return _embed(line)
    runs, cur, cur_sym = [], "", None
    for c in line:
        s = _is_symbol(c)
        if cur and s != cur_sym:
            runs.append((cur, cur_sym))
            cur = ""
        cur, cur_sym = cur + c, s
    if cur:
        runs.append((cur, cur_sym))
    return "".join(r if sym else _embed(r) for r, sym in reversed(runs))


def rtl(text):
    if not isinstance(text, str) or not _HEB.search(text) or _RLE in text:      # כבר עובד - לא פעמיים
        return text
    return "\n".join(_rtl_line(line) if line else line for line in text.split("\n"))


def plain(text):
    return text.replace(_RLE + RLM, "").replace(_RLE, "").replace(_PDF, "") if isinstance(text, str) else text


MAX_RTL_LINE_CHARS = 95   # Tk ב-Windows מצייר שורת RTL ארוכה (~110+ תווים) בחלקים בסדר שגוי (נמדד)


def wrap_lines(text, width_px, measure, max_chars=MAX_RTL_LINE_CHARS):
    """שבירת שורות לפי מילים: עד width_px פיקסלים (0 = בלי מגבלת רוחב) ועד max_chars תווים לשורה."""
    out = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split(" "):
            cand = f"{line} {word}" if line else word
            if line and ((width_px and measure(cand) > width_px) or len(cand) > max_chars):
                out.append(line)
                line = word
            else:
                line = cand
        out.append(line)
    return "\n".join(out)


def rtl_text(widget):
    """
    תיבת טקסט לקריאה בלבד (תנאי שימוש, יומן פעילות): tk.Text לא מכיר RTL, וסימני הפיסוק קפצו לתחילת השורה.
    שוברים לשורות לפי הרוחב בפועל ועוטפים כל שורה, כמו בתוויות. מחזיר append(text); שינוי רוחב מסדר מחדש.
    """
    from tkinter import font as tkfont
    items, seen = [], [0]
    widget.tag_configure("rtl", justify="right")
    bg = _parent_bg(widget.master)                      # Tk מדלג על תיבה נעולה: כאן היא נגישה ב-Tab ונגללת בחיצים
    _raw_configure(widget, takefocus=1, highlightthickness=px(2), highlightbackground=bg, highlightcolor=focus_on(bg))
    for key, n in (("<Up>", -1), ("<Down>", 1)):
        widget.bind(key, lambda e, n=n: (widget.yview_scroll(n, "units"), "break")[1])

    def shaped(text):
        room = widget.winfo_width() - 2 * int(widget.winfo_fpixels(widget.cget("padx"))) - px(20)
        f = tkfont.Font(root=widget, font=widget.cget("font"))
        return rtl(wrap_lines(_clean_symbols(text), room if room > px(80) else 0, f.measure))

    def put(texts, clear=False):
        state = str(widget.cget("state"))
        widget.configure(state="normal")
        if clear:
            widget.delete("1.0", "end")
        for x in texts:
            widget.insert("end", shaped(x) + "\n", "rtl")
        widget.configure(state=state)

    def append(text):
        items.append(text)
        put([text])

    def resized(e):
        if abs(e.width - seen[0]) > 2:
            seen[0] = e.width
            at = widget.yview()
            put(items, clear=True)
            widget.yview_moveto(1.0 if at[1] >= 0.999 and at[0] > 0 else at[0])
    widget.bind("<Configure>", resized, add="+")
    return append


def _clean_symbols(text):
    """Variation selectors and joined emoji are drawn by Tk as extra blank cells: keep one plain symbol."""
    if "\u200d" in text:
        for seq, one in _JOINED.items():
            text = text.replace(seq, one)
    return text.replace("\ufe0f", "")


_JOINED = {"👨‍👩‍👧": "👪", "🧑‍🤝‍🧑": "👥"}


def split_icon(text):
    """"🔎 חיפוש" -> ("search", "חיפוש"). (None, text) when the text does not start with a symbol we draw ourselves."""
    if not isinstance(text, str) or not text:
        return None, text
    clean = _clean_symbols(text).lstrip()
    name = EMOJI_ICONS.get(clean[:1])
    if name is None or not has_icon(name):
        return None, text
    lines = clean.split("\n")
    if any(ln.lstrip()[:1] in EMOJI_ICONS for ln in lines[1:]):       # a list of symbols: keep all lines alike
        return None, text
    return name, clean[1:].lstrip(" ")


def _install_bidi():
    """
    כל טקסט עברי בווידג'טים: הטמעת RTL לכל שורה + שבירת שורות *ידנית*.
    למה ידנית: wraplength של Tk שובר שורה לוגית אחת שעטופה ב-RLE...PDF - וסוף המשפט "קופץ" לתחילת השורה
    (".ההמחשב ... קליט"), וגם שורה ארוכה מאוד (~110+ תווים) מצוירת בחלקים בסדר שגוי. לכן: הטקסט והרוחב
    המבוקש נשמרים בווידג'ט, השבירה נעשית לפי מדידת הגופן, ו-Tk מקבל wraplength=0. cget("text") /
    cget("wraplength") מחזירים את הערכים המקוריים - קוד ובדיקות קיימים לא רואים הבדל.
    wraplength הוא מידה לוגית: נשמר בפיקסלים פיזיים (px) כי מדידת הגופן היא בפיקסלים פיזיים.
    """
    if getattr(tk, "_lg_bidi", False):
        return
    tk._lg_bidi = True
    from tkinter import font as tkfont

    for cls in (tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton, tk.Message, tk.LabelFrame):
        orig_init, orig_conf, orig_cget = cls.__init__, cls.configure, cls.cget
        wraps = cls is not tk.LabelFrame and cls is not tk.Message   # Message שובר בעצמו לפי width

        def _render(self, _conf=orig_conf, _cget=orig_cget, _wraps=wraps, _cls=cls):
            txt = self.__dict__.get("_lg_text")
            if txt is None:
                return
            if not _wraps or not isinstance(txt, str):
                _conf(self, text=rtl(_clean_symbols(txt)) if isinstance(txt, str) else txt)
                return
            if self.__dict__.get("_lg_collapse"):        # הודעת מצב ריקה לא תופסת שורה ריקה בכרטיס
                font = self.__dict__.get("_lg_font")
                if not txt and font is None:
                    self.__dict__["_lg_font"] = str(_cget(self, "font"))
                    _raw_configure(self, font=(FAMILY, 1), text="", image="", compound="none")
                    self.__dict__.pop("_lg_icon_img", None)
                    return
                if not txt:
                    return
                if font is not None:
                    del self.__dict__["_lg_font"]
                    _raw_configure(self, font=font)
            icon, body = split_icon(txt)
            pill = getattr(self, "_lg_pill", False)
            if icon and not pill and (_cls not in (tk.Label, tk.Button) or self.__dict__.get("_lg_user_img")):
                icon = None                              # check boxes keep their own indicator: the words are enough
                body = body if _cls in (tk.Checkbutton, tk.Radiobutton) else txt
            body = _clean_symbols(body)
            wl = self.__dict__.get("_lg_wrap", 0)
            fit = self.__dict__.get("_lg_fit", 0)        # narrower than asked: wrap instead of being cut
            if fit:
                wl = min(wl, fit) if wl else fit
            try:
                f = tkfont.Font(root=self, font=_cget(self, "font"))
            except tk.TclError:
                _raw_configure(self, text=rtl(body))
                return
            line_h = f.metrics("linespace")
            size = icon_px(f) if icon else 0
            gap = int(size * 0.42) if body else 0
            heb = bool(_HEB.search(body))
            room = max(px(40), wl - size - gap) if wl and icon else wl
            text = wrap_lines(body, room, f.measure) if heb or wl else body
            n_lines = text.count("\n") + 1
            self.__dict__["_lg_tw"] = max(f.measure(ln) for ln in text.split("\n")) + size + gap
            if pill:
                # the pill is one image under the text: keep blank room at the start (right) and draw the icon there
                if icon and body:
                    pad = "\u00a0" * max(1, math.ceil((size + gap) / max(1, f.measure("\u00a0"))))
                    text = "\n".join(pad + ln if _HEB.search(ln) else ln + pad for ln in text.split("\n"))
                shown = max(f.measure(ln) for ln in text.split("\n")) if body else 0
                self.__dict__["_lg_icon"] = (icon, size, shown, line_h) if icon else None
                _raw_configure(self, text=rtl(text), wraplength=0)
                return
            _raw_configure(self, text=rtl(text), wraplength=0)
            if icon:
                h = line_h * n_lines if body else size
                ph = _photo(self, ("ic", icon, size, gap, h, line_h, str(_cget(self, "fg"))),
                            lambda: icon_strip(icon, size, _cget(self, "fg"), gap, h, line_h))
                self.__dict__["_lg_icon_img"] = ph
                _raw_configure(self, image=ph, compound="right" if body else "center")
            elif self.__dict__.pop("_lg_icon_img", None) is not None:
                _raw_configure(self, image="", compound="none")

        def _fit_width(self, e, _r=_render):
            """The layout gave less room than the text needs: wrap to that room, so nothing is cut."""
            d = self.__dict__
            if getattr(self, "_lg_pill", False) or "_lg_text" not in d or d.get("_lg_user_img"):
                return
            cur, need = d.get("_lg_fit", 0), self.winfo_reqwidth()
            if not cur:
                if need <= e.width + 1:
                    return
                d["_lg_over"] = need - d.get("_lg_tw", need)          # padding, border, indicator
            elif e.width <= need + 1 and e.width >= need - 1:
                return                                                # got exactly what we asked for
            room = e.width - d.get("_lg_over", 0)
            if room < px(48) or abs(room - cur) <= 2:
                return
            d["_lg_fit"] = room
            _r(self)

        def _px(self, v):
            try:
                if v in (None, "", 0, "0"):
                    return 0
                if isinstance(v, (int, float)):
                    return px(v)
                return int(self.winfo_fpixels(v))
            except (tk.TclError, ValueError):
                return 0

        def __init__(self, master=None, cnf=None, _o=orig_init, _r=_render, _wraps=wraps, _fit_width=_fit_width,
                     **kw):
            cnf = dict(cnf or {})
            text = kw.pop("text", cnf.pop("text", None))
            wl = kw.pop("wraplength", cnf.pop("wraplength", None)) if _wraps else None
            if kw.get("image") or cnf.get("image"):
                self.__dict__["_lg_user_img"] = True
            _o(self, master, cnf, **kw)
            self.__dict__["_lg_wrap"] = _px(self, wl) if wl is not None else 0
            if _wraps:
                self.bind("<Configure>", lambda e: _fit_width(self, e), add="+")
            if text is not None:
                self.__dict__["_lg_text"] = plain(text)
                _r(self)

        def configure(self, cnf=None, _o=orig_conf, _r=_render, _wraps=wraps, **kw):
            if cnf is None and not kw:
                return _o(self)
            if isinstance(cnf, str):            # configure("text") = שאילתה
                return _o(self, cnf)
            merged = dict(cnf or {})
            merged.update(kw)
            changed = False
            if "text" in merged:
                self.__dict__["_lg_text"] = plain(merged.pop("text"))
                changed = True
            if _wraps and "wraplength" in merged:
                self.__dict__["_lg_wrap"] = _px(self, merged.pop("wraplength"))
                changed = True
            if "font" in merged:
                changed = True
            if "image" in merged:
                self.__dict__["_lg_user_img"] = bool(merged["image"])
            if "_lg_icon_img" in self.__dict__ and ("fg" in merged or "foreground" in merged):
                changed = True                          # the icon has the colour of the text
            res = _o(self, merged) if merged else None
            if changed and "_lg_text" in self.__dict__:
                _r(self)
            return res

        def cget(self, key, _o=orig_cget, _wraps=wraps):
            if key == "text" and "_lg_text" in self.__dict__:
                return self.__dict__["_lg_text"]
            if key == "wraplength" and _wraps and "_lg_wrap" in self.__dict__:
                return unpx(self.__dict__["_lg_wrap"])
            v = _o(self, key)
            return plain(v) if key == "text" else v

        cls.__init__, cls.configure, cls.config, cls.cget = __init__, configure, configure, cget
        cls.__getitem__ = cget
        cls._lg_render = _render
    orig_ct, orig_ic = tk.Canvas.create_text, tk.Canvas.itemconfigure

    def create_text(self, *args, _o=orig_ct, **kw):
        if "text" in kw:
            kw["text"] = rtl(kw["text"])
        return _o(self, *args, **kw)

    def itemconfigure(self, tag, cnf=None, _o=orig_ic, **kw):
        if "text" in kw:
            kw["text"] = rtl(kw["text"])
        return _o(self, tag, cnf, **kw)

    tk.Canvas.create_text, tk.Canvas.itemconfigure, tk.Canvas.itemconfig = create_text, itemconfigure, itemconfigure


_install_bidi()

# =====================================================================================
# 3. ערכות צבע (design/tokens.json) - בהירה וכהה
# =====================================================================================
# אקסנט טורקיז עמוק ‎#1D6F6A: לבן עליו = 5.9:1 (טורקיז בהיר יותר לא עובר 4.5:1 עם לבן). כל טקסט עובר 4.5:1 על המשטח שלו.
PALETTES = {
    "light": dict(
        BG="#F2F7F6", CARD_BG="#FFFFFF", CARD_BG_ALT="#E8F1EF", FILL="#E3EDEA", BORDER="#D3E2DF",
        TEXT="#13262A", TEXT_SECONDARY="#4A5F62", TEXT_MUTED="#526669", TEXT_ON_DARK="#FFFFFF",
        BLUE="#1D6F6A", BLUE_DARK="#165A56", LIGHT_BLUE="#DCEFEC", LINK="#196A64", ON_ACCENT="#FFFFFF",
        RED="#C8283B", RED_DARK="#A31F30", RED_BG="#FBE6E9", SOS_FILL="#C8283B",
        GREEN="#28723F", GREEN_BG="#E5F3EA", YELLOW="#9A5A12", YELLOW_BG="#FBF0E1", ORANGE="#C93400",
        NAVY="#14383F", NAVY_2="#1F4C54", BRAND="#14383F", ON_NAVY="#FFFFFF", ON_NAVY_MUTED="#BCD9D4",
        NAV_BG="#FFFFFF", FOCUS="#1D6F6A", SHADOW="#DFE9E7",
        MAP_LOW="#D7ECE8", MAP_MID="#6FB0A7", MAP_HIGH="#14383F", ROUTE_ALT="#82979A", ROUTE_CASING="#FFFFFF",
        MAP_BG="#E8F1EF", CONTROL_BORDER="#6B8587", FIELD="#FFFFFF",
    ),
    "dark": dict(
        BG="#061214", CARD_BG="#0D1C1F", CARD_BG_ALT="#142A2D", FILL="#183034", BORDER="#244347",
        TEXT="#EAF3F1", TEXT_SECONDARY="#ADC4C1", TEXT_MUTED="#91A9A6", TEXT_ON_DARK="#FFFFFF",
        BLUE="#4DBDB0", BLUE_DARK="#35A397", LIGHT_BLUE="#103532", LINK="#8FD3CB", ON_ACCENT="#04120F",
        RED="#FF675A", RED_DARK="#C41A26", RED_BG="#3A1416", SOS_FILL="#D41F2B",
        GREEN="#4ADE80", GREEN_BG="#123222", YELLOW="#FFB547", YELLOW_BG="#3A2710", ORANGE="#FF8A4C",
        NAVY="#0A1C1F", NAVY_2="#142A2D", BRAND="#8FD3CB", ON_NAVY="#FFFFFF", ON_NAVY_MUTED="#A6C7C2",
        NAV_BG="#0A181B", FOCUS="#8FD3CB", SHADOW="#020809",
        MAP_LOW="#14302D", MAP_MID="#2F8379", MAP_HIGH="#B5E4DE", ROUTE_ALT="#7A9594", ROUTE_CASING="#0D1C1F",
        MAP_BG="#142A2D", CONTROL_BORDER="#638A8F", FIELD="#0A181B",
    ),
}
# ניגודיות גבוהה: אותו גוון (ים רגוע), טקסט 7:1 ומעלה, וקווי מתאר ברורים לכרטיסים ולכפתורים במקום צללים.
CONTRAST_OVERRIDES = {
    "light": dict(
        BG="#FFFFFF", CARD_BG="#FFFFFF", CARD_BG_ALT="#EDF5F3", FILL="#DCE9E6", BORDER="#4A5F62",
        TEXT="#000000", TEXT_SECONDARY="#16282B", TEXT_MUTED="#24393C",
        BLUE="#0E4A46", BLUE_DARK="#093633", LIGHT_BLUE="#E2F1EE", LINK="#0B423E",
        RED="#8F1022", RED_DARK="#7A0C1B", RED_BG="#FDF0F2", SOS_FILL="#A8152A",
        GREEN="#0F4A25", GREEN_BG="#EDF7F0", YELLOW="#643504", YELLOW_BG="#FDF6EA", ORANGE="#7A2100",
        NAVY="#0A2429", NAVY_2="#14383F", ON_NAVY_MUTED="#E3F1EE", FOCUS="#000000",
        CONTROL_BORDER="#2F4447", FIELD="#FFFFFF", SHADOW="#FFFFFF",
    ),
    "dark": dict(
        BG="#000000", CARD_BG="#000000", CARD_BG_ALT="#0B1A1C", FILL="#12272A", BORDER="#8FAFB0",
        TEXT="#FFFFFF", TEXT_SECONDARY="#E6F0EE", TEXT_MUTED="#D2E1DF",
        BLUE="#7FE3D6", BLUE_DARK="#A5EDE4", LIGHT_BLUE="#0A2422", LINK="#A5EDE4", ON_ACCENT="#000000",
        RED="#FF9C93", RED_DARK="#A8152A", RED_BG="#22090A", SOS_FILL="#B8182B",
        GREEN="#86F0AC", GREEN_BG="#0A1F14", YELLOW="#FFD08A", YELLOW_BG="#241806", ORANGE="#FFB68F",
        NAVY="#000000", NAVY_2="#12272A", ON_NAVY_MUTED="#D2E1DF", NAV_BG="#000000", FOCUS="#FFFFFF",
        CONTROL_BORDER="#B5CCCB", FIELD="#000000", SHADOW="#000000",
    ),
}
HIGH_CONTRAST = False
_SHADOW_RGBA = {"light": (20, 56, 63, 34), "dark": (0, 0, 0, 150)}
LOGO = "#8FD3CB"            # המגן על הפס הכהה (9:1); האקסנט הכהה כמעט לא נראה שם
THEME = "light"
THEME_LABELS = {"light": "בהיר", "dark": "כהה", "system": "לפי Windows"}

# ערכי ברירת המחדל (בהיר) - כדי ש-T.BG וכו' קיימים כבר בייבוא
BG = CARD_BG = CARD_BG_ALT = FILL = BORDER = TEXT = TEXT_SECONDARY = TEXT_MUTED = TEXT_ON_DARK = ""
BLUE = BLUE_DARK = LIGHT_BLUE = LINK = ON_ACCENT = RED = RED_DARK = RED_BG = SOS_FILL = ""
GREEN = GREEN_BG = YELLOW = YELLOW_BG = ORANGE = NAVY = NAVY_2 = BRAND = ON_NAVY = ON_NAVY_MUTED = ""
NAV_BG = FOCUS = SHADOW = MAP_LOW = MAP_MID = MAP_HIGH = ROUTE_ALT = ROUTE_CASING = MAP_BG = ""
CONTROL_BORDER = FIELD = ""
STATUS_COLORS, STATUS_BG = {}, {}

# ---------------- פלטת חירום (נפרדת בכוונה, לתאימות) ----------------
EMERGENCY_BG = "#2a0710"
EMERGENCY_CARD = "#3d0d18"
EMERGENCY_TEXT = "#ffffff"
EMERGENCY_MUTED = "#f2b8c0"


def system_prefers_dark():
    """Windows: HKCU\\...\\Themes\\Personalize\\AppsUseLightTheme = 0 -> מצב כהה."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def windows_high_contrast():
    """Windows: הגדרות > נגישות > ערכות ניגודיות (SPI_GETHIGHCONTRAST)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        class HighContrast(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint), ("scheme", ctypes.c_wchar_p)]
        hc = HighContrast(ctypes.sizeof(HighContrast), 0, None)
        ok = ctypes.windll.user32.SystemParametersInfoW(0x42, hc.cbSize, ctypes.byref(hc), 0)
        return bool(ok and hc.dwFlags & 1)                                  # HCF_HIGHCONTRASTON
    except Exception:  # noqa: BLE001
        return False


def set_high_contrast(value):
    """value: "1"/"0"/None (None = לפי Windows). לקרוא לפני apply_theme."""
    global HIGH_CONTRAST
    HIGH_CONTRAST = windows_high_contrast() if value in (None, "", "system") else str(value) in ("1", "True")


def resolve_theme(name):
    if name == "system":
        return "dark" if system_prefers_dark() else "light"
    return name if name in PALETTES else "light"


def apply_theme(name="light"):
    """מחליף את כל הטוקנים (T.BG, T.TEXT ...). לקרוא לפני בניית הממשק. מחזיר "light"/"dark"."""
    global THEME, STATUS_COLORS, STATUS_BG
    THEME = resolve_theme(name)
    g = globals()
    g.update(PALETTES[THEME])
    if HIGH_CONTRAST:
        g.update(CONTRAST_OVERRIDES[THEME])
    STATUS_COLORS = {"ok": GREEN, "limited": YELLOW, "unavailable": RED, "not_verified": TEXT_MUTED,
                     "warn": YELLOW, "critical": RED, "pending": YELLOW, "info": LINK}
    STATUS_BG = {"ok": GREEN_BG, "limited": YELLOW_BG, "unavailable": RED_BG, "not_verified": CARD_BG_ALT,
                 "warn": YELLOW_BG, "critical": RED_BG, "pending": YELLOW_BG, "info": LIGHT_BLUE}
    for root in list(_tk_roots):
        try:
            style_root(root)
        except Exception:  # noqa: BLE001
            pass
    return THEME


def is_dark_theme():
    return THEME == "dark"


apply_theme("light")

# הפחתת תנועה: ברירת המחדל לפי Windows (אנימציות בממשק כבויות -> מופחת); ההגדרה באפליקציה גוברת
REDUCED_MOTION = False


def _windows_animations_off():
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        val = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(val), 0)   # SPI_GETCLIENTAREAANIMATION
        return not val.value
    except Exception:  # noqa: BLE001
        return False


def set_reduced_motion(value):
    """value: "1"/"0"/None (None = לפי Windows)."""
    global REDUCED_MOTION
    REDUCED_MOTION = _windows_animations_off() if value in (None, "", "system") else str(value) == "1"


# ---------------- מרווחים, פינות, תנועה (tokens.json) ----------------
SPACE = (4, 8, 12, 16, 20, 24, 32, 40)
RADIUS_CONTROL, RADIUS_CARD, RADIUS_SHEET = 12, 16, 22
TARGET = 44          # גובה מינימלי של משטח לחיצה (מידה לוגית, כולל מקום טבעת הפוקוס)
MOTION_FAST, MOTION_STD, MOTION_EMPH = 160, 240, 360


def animate(widget, duration_ms, step, done=None, frames=None):
    """step(t) עם t 0..1 בעקומת ease-out (קירוב ל-cubic-bezier(.2,.8,.2,1)). בהפחתת תנועה - ישר לסוף.
    לעולם לא בשימוש במסלול שליחת SOS."""
    if REDUCED_MOTION or duration_ms <= 0:
        step(1.0)
        if done:
            done()
        return
    n = frames or max(4, duration_ms // 16)
    state = {"i": 0}

    def tick():
        try:
            if not widget.winfo_exists():
                return
        except tk.TclError:
            return
        state["i"] += 1
        t = min(1.0, state["i"] / n)
        e = 1 - (1 - t) ** 3
        try:
            step(e)
        except tk.TclError:
            return
        if t < 1.0:
            widget.after(max(1, duration_ms // n), tick)
        elif done:
            done()
    tick()


# =====================================================================================
# 4. גופנים
# =====================================================================================
FAMILY = "Segoe UI"
MIN_FONT_SIZE = 10
SCALES = {"normal": 1.0, "large": 1.25, "xlarge": 1.5}
SCALE_LABELS = {"normal": "רגיל", "large": "גדול", "xlarge": "גדול מאוד"}
_scale = 1.0
# סולם הטיפוגרפיה (נקודות; ב-Windows ‏1pt = 1.33px ב-96 DPI): large title / title1-3 / headline / body / ...
TYPE = {"large_title": 26, "title1": 21, "title2": 17, "title3": 15, "headline": 13, "body": 12, "callout": 12,
        "subhead": 11, "footnote": 10, "caption": 10}


def set_scale(name):
    global _scale
    _scale = SCALES.get(name, 1.0)


def get_scale():
    return _scale


# לא Segoe UI Variable (הקרוב ל-SF Pro): אין בו אותיות עבריות - Tk מחליף גופן לכל אות, השורה נשברת לחלקים
# והעברית מוצגת הפוכה (נמצא בצילום מסך). Segoe UI כולל עברית.


def F(size, weight=None, family=FAMILY):
    """גופן מוגדל לפי הסקאלה, ולעולם לא קטן מ-MIN_FONT_SIZE. נקודות - ה-DPI מטופל ב-tk scaling."""
    scaled = max(MIN_FONT_SIZE, int(round(size * _scale)))
    return (family, scaled, weight) if weight else (family, scaled)


def autowrap(label, margin=24):
    """wraplength שמתעדכן לרוחב הרכיב בפועל - טקסט ארוך נשבר לשורות במקום להיחתך."""
    def _fit(event):
        w = max(80, unpx(event.width) - margin)
        if abs(int(label.cget("wraplength") or 0) - w) > 4:
            label.configure(wraplength=w)
    label.bind("<Configure>", _fit, add="+")
    return label


RLM = "‏"
_HEB_CHARS = _HEB


def entry_text(value):
    """הטקסט האמיתי משורת קלט RTL - בלי סימון הכיווון הבלתי נראה."""
    return str(value or "").replace(RLM, "")


def rtl_entry(entry, var):
    """
    שורת קלט בעברית: Tk לא תומך בכיוון RTL בשורת קלט, ורווח שמקלידים אחרי מילה עברית מוצג בצד ימין
    (= בתחילת המשפט) - נראה כאילו "אי אפשר לכתוב רווח" (באג שדווח במסך ה-SOS). סימן RLM בלתי נראה בסוף
    הטקסט (רק כשיש עברית) גורם לרווח להופיע במקום הנכון. מי שקורא את הערך משתמש ב-entry_text().
    """
    busy = [False]

    def fix(*_a):
        if busy[0]:
            return
        raw = var.get()
        clean = raw.replace(RLM, "")
        want = clean + RLM if _HEB_CHARS.search(clean) else clean
        if want == raw:
            return
        try:
            pos = entry.index("insert")
        except tk.TclError:
            pos = len(raw)
        pos -= raw[:pos].count(RLM)
        busy[0] = True
        try:
            var.set(want)
            entry.icursor(min(pos, len(clean)))          # הסמן לפני ה-RLM, כדי שההקלדה תמשיך בטקסט
        finally:
            busy[0] = False
    var.trace_add("write", fix)
    entry.bind("<End>", lambda e: (entry.icursor(len(entry_text(var.get()))), "break")[1], add="+")
    return entry


def bind_activate(widget, command):
    """Enter ורווח מפעילים את הרכיב כשהוא בפוקוס (נגישות מקלדת). כפתור מושבת לא מופעל, והמקש לא ממשיך לחלון:
    Enter על "ביטול" הפעיל גם את ברירת המחדל של החלון."""
    def go(_e):
        if isinstance(widget, tk.Button) and tk.Button.cget(widget, "command"):
            widget.invoke()
        elif command is not None and not (isinstance(widget, tk.Button)
                                          and str(tk.Button.cget(widget, "state")) == "disabled"):
            command()
        return "break"
    for key in ("<Return>", "<KP_Enter>", "<space>"):
        widget.bind(key, go)


def make_clickable(widgets, command, focus=None):
    """שורה/כרטיס שלוחצים עליהם בעכבר: אותה פעולה גם במקלדת. focus = הרכיב שמקבל את הפוקוס (ברירת מחדל: הראשון)."""
    widgets = list(widgets)
    target = focus or widgets[0]
    for w in widgets:
        w.bind("<Button-1>", lambda e: command(), add="+")
        w.__dict__["_lg_click_for"] = target            # מי מפעיל את אותה פעולה במקלדת (בדיקת הנגישות משתמשת בזה)
        try:
            w.configure(cursor="hand2")
        except tk.TclError:
            pass
    if getattr(target, "_lg_pill", False):
        return target                                   # כפתור רגיל בתוך הכרטיס: כבר נגיש ויש לו טבעת משלו
    bg = _parent_bg(target.master)
    _raw_configure(target, takefocus=1, highlightthickness=px(2), highlightcolor=focus_on(bg), highlightbackground=bg)
    bind_activate(target, command)
    return target


# =====================================================================================
# 5. צבעים - עזרים
# =====================================================================================
def _parent_bg(widget):
    try:
        v = widget.cget("bg")
        return v if v else BG
    except (tk.TclError, AttributeError):
        return BG


def _hex_to_rgb(c):
    c = c.lstrip("#")
    if len(c) == 3:  # "#333" -> "#333333" (בלי זה כפתור כהה קיבל טקסט כהה - לא קריא)
        c = "".join(ch * 2 for ch in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


_NAMED = {"white": "#ffffff", "black": "#000000", "SystemButtonFace": "#f0f0f0", "gray50": "#7f7f7f"}


def _rgb(color):
    try:
        return _hex_to_rgb(_NAMED.get(color, color))
    except (ValueError, AttributeError):
        return (255, 255, 255)


def _is_dark(color):
    try:
        r, g, b = _hex_to_rgb(_NAMED.get(color, color))
    except (ValueError, AttributeError):
        return False
    return (0.299 * r + 0.587 * g + 0.114 * b) < 150


def _lum(rgb):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = _lum(_rgb(a)), _lum(_rgb(b))
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def on(bg):
    """צבע הטקסט על משטח צבעוני: לבן או נייבי כהה - מה שנותן ניגודיות גבוהה יותר (WCAG)."""
    dark = "#06101F"
    return "#FFFFFF" if contrast("#FFFFFF", bg) >= contrast(dark, bg) else dark


def focus_on(bg):
    """טבעת פוקוס שנראית על המשטח הזה (3:1): על הפס הכהה של הכותרת הטורקיז לא נראה (2.1:1) - שם היא לבנה."""
    return FOCUS if contrast(FOCUS, bg) >= 3 else on(bg)


def _shade(color, factor=0.9):
    try:
        r, g, b = _hex_to_rgb(_NAMED.get(color, color))
    except (ValueError, AttributeError):
        return color
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * factor))) for v in (r, g, b))


def mix(a, b, t):
    """ערבוב צבעים (t=0 -> a, t=1 -> b). מחליף שקיפות, ש-Tk לא יודע לעשות."""
    ra, rb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(ra, rb))


def hover_of(color):
    """מצב ריחוף/לחיצה: כהה יותר במצב בהיר, בהיר יותר על משטחים כהים."""
    return mix(color, "#000000", 0.08) if not _is_dark(color) else mix(color, "#FFFFFF", 0.10)


def pressed_of(color):
    return mix(color, "#000000", 0.16) if not _is_dark(color) else mix(color, "#FFFFFF", 0.18)


# =====================================================================================
# 6. גרפיקה חדה (Pillow): דגימת-יתר פי 4 -> הקטנה, במקדם ה-DPI האמיתי, במטמון
# =====================================================================================
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageTk
    HAS_PIL = True
except Exception:  # noqa: BLE001
    HAS_PIL = False

SS = 4
_PIL_CACHE = OrderedDict()
_PHOTO_CACHE = weakref.WeakKeyDictionary()


def _cached_pil(key, make):
    img = _PIL_CACHE.get(key)
    if img is None:
        img = make()
        _PIL_CACHE[key] = img
        if len(_PIL_CACHE) > 500:
            _PIL_CACHE.popitem(last=False)
    else:
        _PIL_CACHE.move_to_end(key)
    return img


def _photo(widget, key, make):
    """PhotoImage למפרש ה-Tk של הווידג'ט (מטמון לכל שורש). הקורא שומר הפניה על הווידג'ט."""
    root = widget._root()
    per = _PHOTO_CACHE.get(root)
    if per is None:
        per = OrderedDict()
        _PHOTO_CACHE[root] = per
    ph = per.get(key)
    if ph is None:
        ph = ImageTk.PhotoImage(_cached_pil(key, make), master=widget)
        per[key] = ph
        if len(per) > 400:
            per.popitem(last=False)
    else:
        per.move_to_end(key)
    return ph


def _rrect(draw, box, r, **kw):
    x1, y1, x2, y2 = box
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    draw.rounded_rectangle(box, radius=r, **kw)


def pill_pil(w, h, fill, outer, radius=None, border=None, ring=None, ring_w=0, inset=0):
    """מלבן מעוגל חלק w x h (פיקסלים פיזיים). ring = טבעת פוקוס מחוץ לצורה (inset שמור תמיד)."""
    W, H = max(2, w) * SS, max(2, h) * SS
    im = Image.new("RGB", (W, H), _rgb(outer))
    d = ImageDraw.Draw(im)
    ins = inset * SS
    r = (h / 2 - inset) if radius is None else radius
    if ring:
        _rrect(d, (0, 0, W - 1, H - 1), (r + inset) * SS, fill=_rgb(ring))
        gap = max(1, inset - ring_w) * SS
        _rrect(d, (ring_w * SS, ring_w * SS, W - 1 - ring_w * SS, H - 1 - ring_w * SS), (r + gap / SS) * SS,
               fill=_rgb(outer))
    box = (ins, ins, W - 1 - ins, H - 1 - ins)
    if border:
        _rrect(d, box, r * SS, fill=_rgb(border))
        bw = max(1, px(1)) * SS
        _rrect(d, (box[0] + bw, box[1] + bw, box[2] - bw, box[3] - bw), max(0, r * SS - bw), fill=_rgb(fill))
    else:
        _rrect(d, box, r * SS, fill=_rgb(fill))
    return im.resize((max(2, w), max(2, h)), Image.LANCZOS)


def _card_template(r, fill, border, outer, shadow_rgba, m, mt, mb, dy, blur):
    cl = m + r
    ct, cb = mt + r, r + mb
    Wt, Ht = 2 * cl + 1, ct + cb + 1
    W, H = Wt * SS, Ht * SS
    base = Image.new("RGBA", (W, H), _rgb(outer) + (255,))
    if shadow_rgba and shadow_rgba[3]:
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        _rrect(md, (m * SS, (mt + dy) * SS, W - 1 - m * SS, H - 1 - (mb - dy) * SS), r * SS, fill=shadow_rgba[3])
        mask = mask.filter(ImageFilter.GaussianBlur(max(1, blur) * SS / 2))
        sh = Image.new("RGBA", (W, H), shadow_rgba[:3] + (0,))
        sh.putalpha(mask)
        base = Image.alpha_composite(base, sh)
    d = ImageDraw.Draw(base)
    box = (m * SS, mt * SS, W - 1 - m * SS, H - 1 - mb * SS)
    if border:
        _rrect(d, box, r * SS, fill=_rgb(border) + (255,))
        bw = max(1, px(1)) * SS
        _rrect(d, (box[0] + bw, box[1] + bw, box[2] - bw, box[3] - bw), max(0, r * SS - bw), fill=_rgb(fill) + (255,))
    else:
        _rrect(d, box, r * SS, fill=_rgb(fill) + (255,))
    return base.resize((Wt, Ht), Image.LANCZOS).convert("RGB"), (cl, ct, cb)


def card_pil(w, h, r, fill, border, outer, m, mt, mb, dy, blur):
    """כרטיס w x h עם צל רך, בשיטת nine-patch: הפינות מצוירות פעם אחת, הצלעות נמתחות (מהיר בכל גודל)."""
    shadow = None if HIGH_CONTRAST else _SHADOW_RGBA[THEME]
    tmpl, (cl, ct, cb) = _cached_pil(("cardtpl", r, fill, border, outer, m, mt, mb, dy, blur, THEME, HIGH_CONTRAST),
                                     lambda: _card_template(r, fill, border, outer, shadow, m, mt, mb, dy, blur))
    Wt, Ht = tmpl.size
    w, h = max(w, 2 * cl + 2), max(h, ct + cb + 2)
    out = Image.new("RGB", (w, h), tmpl.getpixel((cl, ct)))
    out.paste(tmpl.crop((0, 0, cl, ct)), (0, 0))
    out.paste(tmpl.crop((Wt - cl, 0, Wt, ct)), (w - cl, 0))
    out.paste(tmpl.crop((0, Ht - cb, cl, Ht)), (0, h - cb))
    out.paste(tmpl.crop((Wt - cl, Ht - cb, Wt, Ht)), (w - cl, h - cb))
    mw, mh = w - 2 * cl, h - ct - cb
    if mw > 0:
        out.paste(tmpl.crop((cl, 0, cl + 1, ct)).resize((mw, ct)), (cl, 0))
        out.paste(tmpl.crop((cl, Ht - cb, cl + 1, Ht)).resize((mw, cb)), (cl, h - cb))
    if mh > 0:
        out.paste(tmpl.crop((0, ct, cl, ct + 1)).resize((cl, mh)), (0, ct))
        out.paste(tmpl.crop((Wt - cl, ct, Wt, ct + 1)).resize((cl, mh)), (w - cl, ct))
    return out


def sos_pil(size, outer, state="normal", focus=False, ring=None):
    """כפתור ה-SOS: הילה כפולה עדינה, דיסק אדום עם מעבר צבע אנכי והדגשה עליונה. מצויר חלק (דגימת-יתר)."""
    S = size * SS
    im = Image.new("RGBA", (S, S), _rgb(outer) + (255,))
    d = ImageDraw.Draw(im)
    c = S / 2
    base = _rgb(SOS_FILL)
    if state == "hover":
        base = _rgb(mix(SOS_FILL, "#000000", 0.08))
    elif state == "pressed":
        base = _rgb(mix(SOS_FILL, "#000000", 0.18))
    halo1 = _rgb(mix(SOS_FILL, outer, 0.88))
    halo2 = _rgb(mix(SOS_FILL, outer, 0.74))
    if focus and ring:
        d.ellipse((SS * 1, SS * 1, S - SS * 1, S - SS * 1), outline=_rgb(ring), width=int(px(3) * SS))
    for rad, col in ((c - px(6) * SS, halo1), (c - px(20) * SS, halo2)):
        d.ellipse((c - rad, c - rad, c + rad, c + rad), fill=col)
    rad = c - px(34) * SS
    disc = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (1, 256))
    top = tuple(min(255, int(v + (255 - v) * 0.16)) for v in base)
    bot = tuple(int(v * 0.86) for v in base)
    for y in range(256):
        t = y / 255
        grad.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,))
    grad = grad.resize((S, S))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse((c - rad, c - rad, c + rad, c + rad), fill=255)
    disc.paste(grad, (0, 0), mask)
    im = Image.alpha_composite(im, disc)
    # טבעת פנימית דקה בהירה - עומק עדין, כמו כפתור זכוכית (שכבה נפרדת: ImageDraw לא ממזג שקיפות)
    ov = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    inner = rad - px(5) * SS
    ImageDraw.Draw(ov).ellipse((c - inner, c - inner, c + inner, c + inner), outline=(255, 255, 255, 70),
                               width=max(1, int(px(1.5) * SS)))
    im = Image.alpha_composite(im, ov)
    return im.resize((size, size), Image.LANCZOS).convert("RGB")


def circle_pil(d_px, fill, outer=None, border=None):
    """outer=None: רקע שקוף (למשל ידית המתג, שיושבת על קצה מעוגל)."""
    S = d_px * SS
    im = Image.new("RGB", (S, S), _rgb(outer)) if outer else Image.new("RGBA", (S, S), _rgb(fill) + (0,))
    dr = ImageDraw.Draw(im)
    if border:
        dr.ellipse((0, 0, S - 1, S - 1), fill=_rgb(border))
        b = max(1, px(1)) * SS
        dr.ellipse((b, b, S - 1 - b, S - 1 - b), fill=_rgb(fill))
    else:
        dr.ellipse((0, 0, S - 1, S - 1), fill=_rgb(fill))
    return im.resize((d_px, d_px), Image.LANCZOS)


def shield_pil(size, fill, outer, mark="#FFFFFF"):
    """סמל המגן של LifeGuard (וקטורי, חד) - במקום אמוג'י שמצויר בגופן אחר."""
    S = size * SS
    im = Image.new("RGB", (S, S), _rgb(outer))
    d = ImageDraw.Draw(im)
    w = S
    pts = [(w * 0.5, w * 0.06), (w * 0.88, w * 0.2), (w * 0.86, w * 0.52), (w * 0.5, w * 0.95),
           (w * 0.14, w * 0.52), (w * 0.12, w * 0.2)]
    d.polygon(pts, fill=_rgb(fill))
    # "V" לבן בתוך המגן
    lw = max(1, int(w * 0.09))
    d.line([(w * 0.32, w * 0.5), (w * 0.46, w * 0.64), (w * 0.7, w * 0.36)], fill=_rgb(mark), width=lw, joint="curve")
    return im.resize((size, size), Image.LANCZOS)


def icon_px(font):
    """גודל האייקון ליד טקסט בגופן הזה: מעט יותר מגובה האותיות, כמו באפליקציות של Windows."""
    return max(px(14), int(round(font.metrics("linespace") * 0.84)))


def icon_pil(name, size, color):
    """אייקון מהסט (ui_icons.py) בצבע אחד על רקע שקוף."""
    im = Image.new("RGBA", (size, size), _rgb(color) + (0,))
    im.putalpha(icon_mask(name, size))
    return im


def icon_strip(name, size, color, gap, h, line_h):
    """האייקון של שורת טקסט: רווח משמאל (לפני הטקסט) וגובה של כל השורות, כך שהוא יושב ליד השורה הראשונה."""
    im = Image.new("RGBA", (size + gap, max(h, size)), (0, 0, 0, 0))
    im.paste(icon_pil(name, size, color), (gap, max(0, (min(line_h, max(h, size)) - size) // 2)))
    return im


def icon_photo(widget, name, size, color):
    return _photo(widget, ("icon", name, size, color), lambda: icon_pil(name, size, color))


def icon(parent, name, size=20, fg=None, bg=None):
    """אייקון בודד כ-Label (size במידה לוגית)."""
    lab = tk.Label(parent, bg=bg or _parent_bg(parent), bd=0)
    if has_icon(name):
        ph = icon_photo(lab, name, px(size), fg or TEXT_SECONDARY)
        lab.__dict__["_lg_img"], lab.__dict__["_lg_user_img"] = ph, True
        _raw_configure(lab, image=ph)
    return lab


def set_image(widget, img_key, make, **conf):
    """מציב תמונה מהמטמון על Label/Button ושומר הפניה (אחרת Tk מוחק אותה)."""
    ph = _photo(widget, img_key, make)
    widget.__dict__["_lg_img"] = ph
    widget.__dict__["_lg_user_img"] = True
    _raw_configure(widget, image=ph, **conf)
    return ph


# =====================================================================================
# 7. רכיבים
# =====================================================================================
class _Pill:
    """מערבב ל-Label/Button: רקע גלולה חלק (תמונה) מתחת לטקסט, בגודל הטקסט או ברוחב שהוקצה (fill)."""

    _PILL_KEYS = {"bg", "background"}
    _lg_pill = True

    def _pill_init(self, fill, outer, radius=None, border=None, ring_inset=0, min_w=0, interactive=False,
                   min_h=0):
        self.__dict__.update(_min_h=min_h, _fill=fill, _outer=outer, _radius=radius, _border=border, _inset=ring_inset,
                             _min_w=min_w, _alloc=0, _img_w=0, _hover=False, _pressed=False, _focus=False,
                             _interactive=interactive, _pad=(px(6), px(2)))
        if HAS_PIL:
            self.bind("<Configure>", self._on_conf, add="+")

    def _on_conf(self, e):
        # אירועי Configure יכולים להגיע *בתוך* configure() (סינכרוני) - בזמן ציור מתעלמים (בלי רקורסיה),
        # ושינוי רוחב אמיתי מצייר פעם אחת כשהממשק פנוי.
        if self.__dict__.get("_busy") or not self._img_w or abs(e.width - self._img_w) <= 2:
            return
        self.__dict__["_alloc"] = e.width
        if not self.__dict__.get("_pending"):
            self.__dict__["_pending"] = True

            def run():
                self.__dict__["_pending"] = False
                try:
                    if self.winfo_exists() and abs(self.winfo_width() - self._img_w) > 2 and self.winfo_width() > 1:
                        self.__dict__["_alloc"] = self.winfo_width()
                        self._pill_render()
                except tk.TclError:
                    pass
            self.after_idle(run)

    def _measure(self):
        _raw_configure(self, image="", padx=self._pad[0], pady=self._pad[1], compound="none")
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        ic = self.__dict__.get("_lg_icon")
        if ic:
            w = max(w, ic[1] + 2 * self._pad[0])
            h = max(h, ic[3] + 2 * self._pad[1])
        return w, h

    def _measure_fit(self):
        """המידה הטבעית; אם ההורה הקצה פחות מזה - הטקסט נשבר לשורות (במקום להיחתך) והגובה גדל."""
        d = self.__dict__
        if d.get("_lg_fit"):
            d["_lg_fit"] = 0
            self._lg_render()
        mw, mh = self._measure()
        room = (self._alloc - 2 * self._inset - 2 * self._pad[0]) if self._alloc else 0
        if room >= px(44) and mw + 2 * self._inset > self._alloc + 2 and d.get("_lg_text"):
            d["_lg_fit"] = room
            self._lg_render()
            mw, mh = self._measure()
            over = mw + 2 * self._inset - self._alloc
            if over > 0:                                    # מילה ארוכה שלא נשברת: מוותרים על ריפוד, לא על אותיות
                mw -= min(over, 2 * max(0, self._pad[0] - px(4)))
        return mw, mh

    def _pill_fill(self):
        f = self._fill
        if self._interactive:
            try:
                if str(tk.Button.cget(self, "state")) == "disabled":
                    return mix(f, self._outer, 0.45)
            except tk.TclError:
                pass
            if self._pressed:
                return pressed_of(f)
            if self._hover:
                return hover_of(f)
        return f

    def _pill_render(self):
        if not HAS_PIL:
            _raw_configure(self, bg=self._fill)
            return
        if self.__dict__.get("_busy"):
            return
        self.__dict__["_busy"] = True
        try:
            self._pill_render_now()
        except tk.TclError:
            pass
        finally:
            self.__dict__["_busy"] = False

    def _pill_render_now(self):
        mw, mh = self._measure_fit()
        ins = self._inset
        w = max(mw + 2 * ins, self._min_w, self._alloc or 0)
        h = max(mh + 2 * ins, self._min_h)
        ring = focus_on(self._outer) if (self._focus and self._interactive) else None
        fill = self._pill_fill()
        r = None if self._radius is None else min(self._radius, (h - 2 * ins) / 2)
        border = self._border
        if border is None and HIGH_CONTRAST and contrast(fill, self._outer) < 3:
            border = CONTROL_BORDER if self._interactive else BORDER       # משטח בהיר על רקע בהיר: קו מתאר
        ic = self.__dict__.get("_lg_icon")
        key = ("pill", w, h, fill, self._outer, r, border, ring, ins)
        if ic:
            fg = str(tk.Label.cget(self, "fg"))
            if self._interactive and str(tk.Button.cget(self, "state")) == "disabled":
                fg = str(tk.Button.cget(self, "disabledforeground"))
            name, size, shown, _lh = ic
            x = int(round((w + shown) / 2)) - size if shown else (w - size) // 2
            key += (name, size, x, fg)

        def make():
            im = pill_pil(w, h, fill, self._outer, r, border, ring, px(2), ins)
            if ic:
                art = icon_pil(name, size, fg)
                im.paste(art, (x, (h - size) // 2), art)
            return im
        set_image(self, key, make, compound="center", padx=0, pady=0)
        self.__dict__["_img_w"] = w

    def _pill_configure(self, base, cnf, kw):
        merged = dict(cnf or {}) if isinstance(cnf, dict) else {}
        merged.update(kw)
        rerender = False
        for k in list(merged):
            if k in self._PILL_KEYS:
                self.__dict__["_fill"] = merged.pop(k)
                rerender = True
            elif k in ("activebackground",):
                merged.pop(k)
            elif k in ("text", "font", "state", "fg", "foreground"):
                rerender = rerender or k not in ("fg", "foreground") or bool(self.__dict__.get("_lg_icon"))
        res = base.configure(self, merged) if merged else None
        if "fg" in merged or "foreground" in merged:
            fg = merged.get("fg", merged.get("foreground"))
            try:
                _raw_configure(self, activeforeground=fg)
            except tk.TclError:
                pass
        if rerender:
            self._pill_render()
        return res


class PillButton(_Pill, tk.Button):
    """כפתור בסגנון iOS: גלולה/מלבן מעוגל חלק, ריחוף, לחיצה, טבעת פוקוס, Enter/רווח. API של tk.Button."""

    def __init__(self, parent, text="", command=None, fill=None, fg=None, size=12, bold=True, padx=18, pady=10,
                 radius=RADIUS_CONTROL, min_w=0, min_h=TARGET, **kw):
        outer = _parent_bg(parent)
        fill = fill or CARD_BG_ALT
        if fg is None:
            fg = auto_fg(fill)
        kw.pop("activebackground", None)
        kw.pop("highlightthickness", None)
        kw.pop("bg", None)
        super().__init__(parent, text=text, command=command, bg=outer, fg=fg, activebackground=outer,
                         activeforeground=fg, font=F(size, "bold" if bold else None), bd=0, relief="flat",
                         overrelief="flat", cursor="hand2", takefocus=True, highlightthickness=0,
                         disabledforeground=TEXT_MUTED, **kw)
        self._pill_init(fill, outer, radius=px(radius) if radius is not None else None, ring_inset=px(3),
                        min_w=min_w, interactive=True, min_h=px(min_h))
        self.__dict__["_pad"] = (px(padx), px(pady))
        bind_activate(self, command)
        for ev, attr, val in (("<Enter>", "_hover", True), ("<Leave>", "_hover", False),
                              ("<FocusIn>", "_focus", True), ("<FocusOut>", "_focus", False)):
            self.bind(ev, lambda e, a=attr, v=val: self._set_state(a, v), add="+")
        self.bind("<ButtonPress-1>", lambda e: self._set_state("_pressed", True), add="+")
        self.bind("<ButtonRelease-1>", lambda e: self._set_state("_pressed", False), add="+")
        self._pill_render()

    def _set_state(self, attr, val):
        if self.__dict__.get(attr) != val:
            self.__dict__[attr] = val
            if attr == "_hover" and not val:
                self.__dict__["_pressed"] = False
            try:
                self._pill_render()
            except tk.TclError:
                pass

    def configure(self, cnf=None, **kw):
        if cnf is None and not kw or isinstance(cnf, str):
            return tk.Button.configure(self, cnf, **kw) if cnf else tk.Button.configure(self)
        return self._pill_configure(tk.Button, cnf, kw)

    config = configure

    def cget(self, key):
        if key in ("bg", "background"):
            return self._fill
        return tk.Button.cget(self, key)

    __getitem__ = cget


class Chip(_Pill, tk.Label):
    """תגית סטטוס: גלולה צבעונית חלקה. configure(text, fg, bg) כמו Label (bg = צבע הגלולה)."""

    def __init__(self, parent, text, fill, fg, size=10, bold=True, padx=10, pady=3, radius=None, border=None):
        outer = _parent_bg(parent)
        super().__init__(parent, text=text, font=F(size, "bold" if bold else None), fg=fg, bg=outer, bd=0)
        self._pill_init(fill, outer, radius=radius, border=border)
        self.__dict__["_pad"] = (px(padx), px(pady))
        self._pill_render()

    def configure(self, cnf=None, **kw):
        if cnf is None and not kw or isinstance(cnf, str):
            return tk.Label.configure(self, cnf, **kw) if cnf else tk.Label.configure(self)
        return self._pill_configure(tk.Label, cnf, kw)

    config = configure

    def cget(self, key):
        if key in ("bg", "background"):
            return self._fill
        return tk.Label.cget(self, key)

    __getitem__ = cget


def auto_fg(fill):
    """טקסט על כפתור: משני (אפור-תכלת) = כחול; צבעוני = לבן/כהה לפי ניגודיות; משטח = טקסט רגיל."""
    if fill in (CARD_BG_ALT, LIGHT_BLUE, FILL):
        return LINK
    if fill in (CARD_BG, BG, NAV_BG):
        return TEXT
    return on(fill)


def _button_fill(bg):
    """אדום כטקסט (RED) שונה במצב כהה מאדום כמילוי כפתור (SOS_FILL, לבן עליו 4.5:1+)."""
    return SOS_FILL if bg == RED else bg


def big_button(parent, text, command, bg=None, fg=None, size=12, bold=True, padx=18, pady=10, **kw):
    """כפתור עם משטח לחיצה גדול (44px+), פינות מעוגלות, ריחוף/לחיצה וטבעת פוקוס. צבע הטקסט אוטומטי."""
    fill = _button_fill(bg or CARD_BG_ALT)
    width_chars = kw.pop("width", None)
    min_w = 0
    if width_chars:
        try:
            from tkinter import font as tkfont
            min_w = int(width_chars) * tkfont.Font(root=parent, font=F(size)).measure("0")
        except (tk.TclError, ValueError):
            min_w = 0
    return PillButton(parent, text=text, command=command, fill=fill, fg=fg, size=size, bold=bold, padx=padx,
                      pady=pady, min_w=min_w, **kw)


def primary_button(parent, text, command, **kw):
    return big_button(parent, text, command, bg=BLUE, **kw)


def secondary_button(parent, text, command, **kw):
    return big_button(parent, text, command, bg=CARD_BG_ALT, **kw)


def destructive_button(parent, text, command, **kw):
    return big_button(parent, text, command, bg=RED_BG, fg=RED, **kw)


def plain_button(parent, text, command, size=11, fg=None, bold=False, **kw):
    """כפתור טקסט (כמו "Edit" ב-iOS): בלי מילוי, טקסט כחול, ריחוף עדין."""
    bg = _parent_bg(parent)
    return PillButton(parent, text=text, command=command, fill=bg, fg=fg or LINK, size=size, bold=bold,
                      padx=10, pady=6, **kw)


def list_rows(parent, rows, size=12):
    """
    רשימה בסגנון "הגדרות" של iOS: שורות לחיצות, חץ בצד השמאלי (בעברית - כיוון ההמשך), וקו מפריד דק
    בין השורות שמוזח מהקצה כמו ב-iOS. rows = [(טקסט, פקודה), ...]. מחזיר את רשימת הכפתורים.
    ריחוף צובע את כל השורה (גם את החץ).
    """
    bg = _parent_bg(parent)
    out = []
    for i, (text, cmd) in enumerate(rows):
        row = tk.Frame(parent, bg=bg)
        row.pack(fill="x")
        chev = icon(row, "chevron_left", 14, TEXT_MUTED, bg)
        chev.configure(cursor="hand2")
        chev.pack(side="left", padx=(8, 0))
        chev.bind("<Button-1>", lambda e, c=cmd: c())
        btn = tk.Button(row, text=text, command=cmd, bg=bg, fg=TEXT, activebackground=hover_of(bg),
                        activeforeground=TEXT, font=F(size), bd=0, relief="flat", anchor="e", justify="right",
                        padx=6, pady=11, cursor="hand2", takefocus=True)
        btn.pack(side="right", fill="x", expand=True)
        chev.__dict__["_lg_click_for"] = btn

        def hov(on_, r=row, b=btn, c=chev):
            col = hover_of(bg) if on_ else bg
            for w in (r, b, c):
                try:
                    _raw_configure(w, bg=col)
                except tk.TclError:
                    pass
        for w in (row, btn, chev):
            w.bind("<Enter>", lambda e, h=hov: h(True), add="+")
            w.bind("<Leave>", lambda e, h=hov: h(False), add="+")
        if i < len(rows) - 1:
            tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", padx=(0, 36))   # מוזח מימין, אחרי האייקון
        out.append(btn)
    return out


def label(parent, text="", size=11, fg=None, bg=None, bold=False, **kw):
    kw.setdefault("justify", "right")
    lab = tk.Label(parent, text=text, font=F(size, "bold" if bold else None), fg=fg or TEXT,
                   bg=bg if bg is not None else _parent_bg(parent), **kw)
    if text == "":                      # שורת מצב שתתמלא אחר כך: עד אז בלי שורה ריקה
        lab.__dict__["_lg_collapse"] = True
        lab.configure(text="")
    return lab


def form_card(parent, title, note=None, pady=(0, 14)):
    """כרטיס של טופס: כותרת, הסבר קצר, ומתחת השדות. מחזיר את גוף הכרטיס."""
    c, b = card(parent)
    c.pack(fill="x", pady=pady)
    label(b, title, TYPE["headline"], bold=True, anchor="e", wraplength=440).pack(fill="x")
    if note:
        n = label(b, note, TYPE["footnote"], TEXT_MUTED, anchor="e", wraplength=440)
        n.pack(fill="x", pady=(2, 4))
        autowrap(n, margin=8)
    return b


def surface(parent, padding=12, pady=(0, 8)):
    """יחידת תוכן בתוך רשימה: כרטיס על רקע המסך; בתוך כרטיס (למשל מסך SOS) - משטח שקט, בלי כרטיס בתוך כרטיס."""
    if _parent_bg(parent) == CARD_BG:
        f = tk.Frame(parent, bg=CARD_BG_ALT, highlightthickness=1 if HIGH_CONTRAST else 0, highlightbackground=BORDER)
        f.pack(fill="x", pady=pady)
        b = tk.Frame(f, bg=CARD_BG_ALT)
        b.pack(fill="x", padx=padding, pady=max(4, padding - 4))
        return f, b
    c, b = card(parent, padding=padding)
    c.pack(fill="x", pady=pady)
    return c, b


def field(parent, text, var, secret=False, size=12, **kw):
    """תווית מעל שדה קלט, שניהם ברוחב מלא. מחזיר את ה-Entry."""
    lab = label(parent, text, TYPE["subhead"], TEXT_SECONDARY, anchor="e", wraplength=440)
    lab.pack(fill="x", pady=(8, 3))
    kw.setdefault("justify", "right")
    e = tk.Entry(parent, textvariable=var, font=F(size), show="•" if secret else "", **kw)
    e.pack(fill="x")
    return e


def check(parent, text, var, command=None, size=11, **kw):
    """תיבת סימון עם משטח לחיצה ברוחב השורה."""
    bg = _parent_bg(parent)
    c = tk.Checkbutton(parent, text=text, variable=var, font=F(size), bg=bg, fg=TEXT, activebackground=bg,
                       activeforeground=TEXT, anchor="e", justify="right", pady=5, **({"command": command} if command else {}),
                       **kw)
    c.pack(fill="x")
    return c


def choice(parent, var, values, **kw):
    """רשימת בחירה אחידה (במקום ttk.Combobox)."""
    return tk.OptionMenu(parent, var, *values, **kw)


def chip(parent, text, level="not_verified", size=10, bg=None):
    """תגית סטטוס צבעונית (טקסט צבעוני על גלולה בהירה תואמת)."""
    return Chip(parent, text, bg or STATUS_BG.get(level, CARD_BG_ALT), STATUS_COLORS.get(level, TEXT_MUTED), size=size)


def section_label(parent, text):
    """כותרת קבוצה מעל כרטיס (כמו ב-iOS: אותיות קטנות ומעומעמות)."""
    lab = label(parent, text, TYPE["footnote"], TEXT_MUTED, bold=True, anchor="e")
    lab.pack(fill="x", padx=(0, 6), pady=(6, 4))
    return lab


def separator(parent, padx=0, pady=8):
    tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", padx=padx, pady=pady)


class RoundedCard(tk.Canvas):
    """
    כרטיס מעוגל עם צל רך (תמונה חלקה, nine-patch). התוכן נכנס ל-self.body (Frame רגיל).
    גובה הכרטיס נקבע אוטומטית לפי התוכן; הרוחב לפי ה-layout של ההורה. radius/padding במידות לוגיות.
    """

    def __init__(self, parent, bg=None, radius=RADIUS_CARD, padding=16, outer_bg=None, border=None,
                 elevation=1, **kw):
        outer = outer_bg or _parent_bg(parent)
        bg = bg or CARD_BG
        super().__init__(parent, bg=outer, highlightthickness=0, bd=0, **kw)
        if border is None and HIGH_CONTRAST:
            border = BORDER
        elif border is None and THEME == "dark":
            border = mix(bg, BORDER, 0.6)
        self.card_bg, self.border, self.outer = bg, border, outer
        self.radius, self.padding = px(radius), px(padding)
        self._m = px(4) if elevation else 0
        self._mt = px(2) if elevation else 0
        self._dy = px(2) if elevation else 0
        self._mb = self._m + self._dy if elevation else 0
        self._blur = px(8) if elevation else 0
        self.body = tk.Frame(self, bg=bg)
        self._win = self.create_window(self._m + self.padding, self._mt + self.padding, window=self.body, anchor="nw")
        self._img_id = None
        self._last = None
        self.bind("<Configure>", self._redraw)
        self.body.bind("<Configure>", self._fit)

    def _height(self):
        v = tk.Canvas.cget(self, "height")
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return int(self.winfo_fpixels(v))

    def _fit(self, _e=None):
        h = self.body.winfo_reqheight() + 2 * self.padding + self._mt + self._mb
        if self._height() != h:
            _raw_configure(self, height=h)
        self._redraw()

    def _redraw(self, _e=None):
        # ההורה הקצה יותר מגובה התוכן (אריחים בשורה אחת, כרטיס שממלא חלון)? הכרטיס ממלא את כל השטח
        w, h = self.winfo_width(), max(self._height(), self.winfo_height())
        if w < 10:
            return
        if (w, h) != self._last:
            self._last = (w, h)
            if HAS_PIL:
                key = ("card", w, h, self.radius, self.card_bg, self.border, self.outer, self._m, self._mt,
                       self._mb, self._dy, self._blur, THEME, HIGH_CONTRAST)
                ph = _photo(self, key, lambda: card_pil(w, h, self.radius, self.card_bg, self.border, self.outer,
                                                        self._m, self._mt, self._mb, self._dy, self._blur))
                self.__dict__["_lg_img"] = ph
                if self._img_id is None:
                    self._img_id = self.create_image(0, 0, image=ph, anchor="nw", tags="bgshape")
                else:
                    self.itemconfigure(self._img_id, image=ph)
            else:
                self.delete("bgshape")
                _round_rect(self, self._m, self._mt, w - self._m, h - self._mb, self.radius, fill=self.card_bg,
                            outline=self.border or self.card_bg, tags="bgshape")
            self.tag_lower("bgshape")
        self.itemconfigure(self._win, width=max(1, w - 2 * self._m - 2 * self.padding))


def _round_rect(canvas, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


def card(parent, **kw):
    """מחזיר (card, body) - נוחות."""
    c = RoundedCard(parent, **kw)
    return c, c.body


class SlimScrollbar(tk.Canvas):
    """פס גלילה דק בסגנון macOS/iOS (גלולה חלקה), תואם tk.Scrollbar: set(lo, hi) ו-command=yview."""

    def __init__(self, parent, command, bg=None):
        bg = bg or _parent_bg(parent)
        super().__init__(parent, width=10, bg=bg, highlightthickness=0, bd=0)
        self.command, self._bg = command, bg
        self._lg_click_for = parent                     # במקלדת: PageUp / PageDown וגלילה אוטומטית אל הפוקוס
        self._lo, self._hi, self._drag = 0.0, 1.0, None
        self._hover = False
        self._img = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def _set_hover(self, v):
        self._hover = v
        self._draw()

    def set(self, lo, hi):
        self._lo, self._hi = float(lo), float(hi)
        self._draw()

    def _draw(self):
        self.delete("all")
        if self._hi - self._lo >= 0.999:
            return
        h, w = self.winfo_height(), self.winfo_width()
        if h < 10:
            return
        y1, y2 = int(self._lo * h), int(self._hi * h)
        th = max(px(24), y2 - y1)
        bw = px(6) if self._hover else px(4)
        col = mix(TEXT_MUTED, self._bg, 0.25 if self._hover else 0.45)
        if HAS_PIL:
            ph = _photo(self, ("sb", bw, th, col, self._bg), lambda: pill_pil(bw, th, col, self._bg))
            self._img = ph
            self.create_image(w - bw - px(2), y1, image=ph, anchor="nw")
        else:
            self.create_rectangle(w - bw - px(2), y1, w - px(2), y1 + th, fill=col, outline="")

    def _press(self, e):
        h = max(1, self.winfo_height())
        f = e.y / h
        if self._lo <= f <= self._hi:
            self._drag = (e.y, self._lo)
        else:
            self.command("moveto", max(0.0, f - (self._hi - self._lo) / 2))

    def _motion(self, e):
        if self._drag is None:
            return
        h = max(1, self.winfo_height())
        y0, lo0 = self._drag
        self.command("moveto", max(0.0, lo0 + (e.y - y0) / h))


def _paint_now(widget):
    """Windows מצייר עכשיו את כל מה שנחשף בתוך הרכיב, במקום כשיתפנה. בלי זה, בגלילה מהירה כמה הזזות קורות לפני ציור
    אחד, והשאריות נמרחות על המסך (הכי בולט כשהמחשב עמוס)."""
    if sys.platform == "win32":
        import ctypes
        RDW_UPDATENOW, RDW_ALLCHILDREN = 0x0100, 0x0080
        ctypes.windll.user32.RedrawWindow(widget.winfo_id(), None, None,
                                          RDW_UPDATENOW | RDW_ALLCHILDREN)


class ScrollView(tk.Frame):
    """
    אזור גלילה אנכי: התוכן (self.inner) מוזז כחלון אחד בתוך המסגרת.
    למה לא Canvas: ב-Canvas כל צעד מצייר מחדש את כל המשטח (כ-26ms לצעד במסך 4K, מול כ-13ms כאן), וגלגלת קפצה 30%
    מגובה המסך בלי תנועת ביניים. אותו ממשק כמו Canvas: yview / yview_moveto / yview_scroll. בהפחתת תנועה - קפיצה
    ישירה, בלי אנימציה.
    """
    NOTCH = 110          # צעד גלגלת אחד, במידות לוגיות (כמו בדפדפן)
    TAU = 0.055          # קבוע הזמן של ההאטה (שניות)
    FRAME_MS = 1         # מנוחה בין ציור לציור (לשאר האירועים). 8 הוריד כ-30% מהפריימים: השעון של Windows מעגל ל-16ms

    def __init__(self, parent, bg=None, width=None):
        bg = bg or _parent_bg(parent)
        super().__init__(parent, bg=bg, width="10c", height="7c")          # ברירת המחדל של Canvas
        self.on_scroll = None                                              # on_scroll(lo, hi) - פס הגלילה
        self._pos, self._target, self._after, self._last = 0.0, 0.0, None, 0.0
        self._glide = self._dead = False
        self.inner = tk.Frame(self, bg=bg)
        size = {"width": px(width)} if width else {"relwidth": 1.0}
        self.inner.tk.call("place", "configure", self.inner._w, "-x", 0, "-y", 0, "-anchor", "nw",
                           *[x for k, v in size.items() for x in (f"-{k}", v)])
        self.inner.bind("<Configure>", self._layout)
        self.bind("<Configure>", self._layout)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._sizes = None
        _install_wheel(self)

    # ---------- מידות ----------
    def _range(self):
        """(גובה התוכן, כמה אפשר לגלול) בפיקסלים פיזיים."""
        h = max(1, self.inner.winfo_height())
        return h, max(0, h - self.winfo_height())

    def _layout(self, _e=None):
        sizes = (self.inner.winfo_height(), self.winfo_height())
        if sizes != self._sizes:                   # גם הזזה של התוכן שולחת Configure; רק שינוי גודל מעניין
            self._sizes = sizes
            self._target = min(self._target, self._range()[1])
            self._move(self._pos)

    def _move(self, pos):
        top = self._range()[1]
        old, self._pos = int(round(self._pos)), min(max(0.0, pos), top)
        y = int(round(self._pos))
        if y != old:
            # ישירות ל-Tk: place של המודול מכפיל במקדם ה-DPI, וכאן אלה כבר פיקסלים פיזיים
            self.inner.tk.call("place", "configure", self.inner._w, "-y", -y)
        if self.on_scroll:
            self.on_scroll(*self.yview())

    # ---------- ממשק תואם Canvas ----------
    def yview(self, *args):
        if not args:
            h, top = self._range()
            return (self._pos / h, min(1.0, (self._pos + self.winfo_height()) / h)) if top else (0.0, 1.0)
        if args[0] == "moveto":                    # גרירת הפס: אירוע לכל תזוזת עכבר, ולכן דרך _tick כמו הגלגלת
            return self.scroll_by(float(args[1]) * self._range()[0] - (self._target if self._after else self._pos),
                                  smooth=False)
        return self.yview_scroll(int(args[1]), args[2])

    def yview_moveto(self, fraction):
        """מיד, בלי אנימציה (חזרה לראש הדף)."""
        self._stop()
        self._move(float(fraction) * self._range()[0])
        self._target = self._pos

    def yview_scroll(self, number, what="units"):
        self.scroll_by(number * (self.winfo_height() * 0.9 if what.startswith("p") else px(self.NOTCH) / 3))

    def reveal(self, widget, margin=14):
        """גולל רק כמה שצריך כדי שהרכיב ייראה כולו (פוקוס מקלדת שעבר לרכיב מחוץ למסך)."""
        y = widget.winfo_rooty() - self.winfo_rooty()
        h, view, m = widget.winfo_height(), self.winfo_height(), px(margin)
        if y < m:
            d = y - m
        elif y + h > view - m:
            d = min(y + h - view + m, y - m)
        else:
            return
        self.scroll_by(self._pos + d - (self._target if self._after else self._pos))

    # ---------- תנועה ----------
    def scroll_by(self, delta, smooth=True):
        """delta בפיקסלים פיזיים. צעדים מהירים מצטברים ליעד אחד, והתנועה ממשיכה אליו ברצף.
        גם בלי אנימציה זזים רק ב-_tick: הזזה בכל אירוע מקדימה את הציור ומשאירה "מריחות" על המסך."""
        self._target = min(max(0.0, (self._target if self._after else self._pos) + delta), self._range()[1])
        self._glide = smooth and not REDUCED_MOTION
        if self._after is None and self._target != self._pos:
            self._last = time.perf_counter() - 1 / 60
            self._after = self.after_idle(self._tick)

    def wheel(self, delta):
        """-> True אם יש כאן מה לגלול. משטח מגע שולח צעדים קטנים (פחות מ-120): הם כבר חלקים, בלי אנימציה."""
        if not self._range()[1]:
            return False
        self.scroll_by(-delta / 120 * px(self.NOTCH), smooth=abs(delta) >= 120)
        return True

    def _tick(self):
        self._after = None
        now = time.perf_counter()
        # לפי הזמן שעבר ולא לפי מספר הפריימים: כשהמחשב עמוס יש פחות פריימים, אבל התנועה לא מתארכת
        left = (self._target - self._pos) * math.exp(-(now - self._last) / self.TAU) if self._glide else 0.0
        self._last = now
        if abs(left) < 0.5:
            self._move(self._target)
            left = 0.0
        else:
            self._move(self._target - left)
        # מזיזים ומציירים מיד, והצעד הבא מתחיל רק כשאין ציור ממתין (idle): אחרת בגלילה מהירה המסך "נמרח"
        self.update_idletasks()
        if self._dead:
            return
        _paint_now(self)
        self._after = self.after_idle(self._wait_for_paint)

    def _wait_for_paint(self):
        self._after = self.after(self.FRAME_MS, self._painted)

    def _painted(self):
        self._after = self.after_idle(self._next)

    def _next(self):
        self._after = None
        if self._target != self._pos:
            self._tick()

    def _stop(self):
        if self._after is not None:
            self.after_cancel(self._after)
            self._after = None

    def _on_destroy(self, e):
        if e.widget is self:
            self._dead = True
            self._stop()


def _install_wheel(widget):
    """מאזין גלגלת אחד לכל האפליקציה: גולל את אזור הגלילה שמתחת לסמן. (קודם כל אזור רשם וביטל מאזין ב-Enter/Leave,
    והגלגלת הפסיקה לעבוד אחרי שהסמן עבר בין רקע לתוכן.)"""
    root = widget._root()
    if getattr(root, "_lg_wheel", False):
        return
    root._lg_wheel = True

    def on_wheel(e):
        w = e.widget
        delta = e.delta or {4: 120, 5: -120}.get(e.num, 0)
        while isinstance(w, tk.Misc) and delta:                 # מחרוזת = חלון פנימי של Tk (למשל רשימה נפתחת)
            if isinstance(w, ScrollView) and w.wheel(delta):
                return
            if isinstance(w, (tk.Text, tk.Listbox)) and tuple(w.yview()) != (0.0, 1.0):
                return                                          # תיבת טקסט או רשימה גוללת את עצמה
            if isinstance(w, (tk.Toplevel, tk.Tk)):
                return
            w = w.master
    for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(ev, on_wheel, add="+")


def scrollable(parent, bg=None, width=None):
    """מחזיר (outer, inner): מסגרת עם גלילה אנכית חלקה (גלגלת + PageUp/Down) ופס גלילה דק. outer.canvas = ScrollView.
    width: רוחב תוכן קבוע (מידה לוגית); בלי זה התוכן ממלא את הרוחב."""
    bg = bg or _parent_bg(parent)
    outer = tk.Frame(parent, bg=bg)
    view = ScrollView(outer, bg=bg, width=width)
    bar = SlimScrollbar(outer, command=view.yview, bg=bg)
    view.on_scroll = bar.set
    bar.pack(side="left", fill="y")
    view.pack(side="right", fill="both", expand=True)
    outer.canvas = view
    outer.bind_all_keys = lambda top: (
        top.bind("<Prior>", lambda e: (view.yview_scroll(-1, "pages"), "break")[1]),
        top.bind("<Next>", lambda e: (view.yview_scroll(1, "pages"), "break")[1]),
    )
    return outer, view.inner


def _reading_order(widgets):
    """סדר קריאה בעברית: שורות מלמעלה למטה, ובכל שורה מימין לשמאל. עמודות זו לצד זו = שורה אחת (הימנית כולה קודם)."""
    rows = []
    for w in sorted(widgets, key=lambda w: w.winfo_rooty()):
        y, h = w.winfo_rooty(), w.winfo_height()
        for r in rows:
            if min(r[0] + r[1], y + h) - max(r[0], y) > 0.5 * min(r[1], h):
                r[2].append(w)
                break
        else:
            rows.append((y, h, [w]))
    return [w for _y, _h, ws in rows for w in sorted(ws, key=lambda w: -(w.winfo_rootx() + w.winfo_width()))]


def focus_order(win):
    """כל עצירות ה-Tab בחלון, בסדר הקריאה. Tk עצמו עובר לפי סדר היצירה בקוד, שלא תמיד תואם למה שרואים."""
    out = []

    def visit(w):
        kids = [c for c in w.winfo_children() if not isinstance(c, (tk.Toplevel, tk.Menu)) and c.winfo_viewable()]
        for c in _reading_order(kids):
            if win.tk.getboolean(win.tk.call("tk::FocusOK", c._w)):
                out.append(c)
            visit(c)
    visit(win)
    return out


def _install_focus_order(root):
    """מחליף את tk_focusNext / tk_focusPrev (מה ש-Tab ו-Shift+Tab קוראים להם) בסדר הקריאה."""
    tcl = root.tk
    tcl.call("auto_load", "tk_focusNext")

    def step(path, d):
        try:
            w = root.nametowidget(path)
            order = focus_order(w.winfo_toplevel())
            if order:
                i = order.index(w) + d if w in order else (0 if d > 0 else -1)
                return order[i % len(order)]._w
        except (tk.TclError, KeyError, ValueError):
            pass
        return path
    nxt, prv = root.register(lambda p: step(p, 1)), root.register(lambda p: step(p, -1))
    tcl.eval("proc tk_focusNext {w} {return [%s $w]}" % nxt)
    tcl.eval("proc tk_focusPrev {w} {return [%s $w]}" % prv)
    # בתיבת טקסט Tk מכניס תו טאב והמקלדת נתקעת בה; כאן Tab תמיד ממשיך הלאה
    for key, d in (("<Tab>", 1), ("<Shift-Tab>", -1)):
        root.bind_class("Text", key, lambda e, d=d: (
            (e.widget.tk_focusNext() if d > 0 else e.widget.tk_focusPrev()).focus_set(), "break")[1])


def _install_keyboard(root):
    """
    מאזיני מקלדת אחידים לכל האפליקציה (פעם אחת לכל שורש):
    - פוקוס שעבר במקלדת לרכיב שמחוץ לאזור הנראה גולל אותו לתצוגה;
    - PageUp / PageDown גוללים את המסך הנוכחי גם כשהפוקוס לא בתוכו;
    - שדה קלט בפוקוס: מסגרת עבה בצבע הפוקוס (העובי מתחלף עם הריפוד הפנימי, כך ששום דבר לא זז);
    - Enter מפעיל כל כפתור (ב-Tk רק רווח).
    """
    if getattr(root, "_lg_keys", False):
        return
    root._lg_keys = True
    _install_focus_order(root)
    mouse = {"t": 0.0}
    root.bind_all("<ButtonPress>", lambda e: mouse.update(t=time.perf_counter()), add="+")

    def field(w, on_):
        d = w.__dict__
        if on_ and "_lg_ring" not in d:
            ht, bd = int(str(w.cget("highlightthickness"))), int(str(w.cget("bd")))
            extra = max(0, min(px(2) - ht, bd))
            d["_lg_ring"] = (ht, bd)
            _raw_configure(w, highlightthickness=ht + extra, bd=bd - extra)
        elif not on_ and "_lg_ring" in d:
            ht, bd = d.pop("_lg_ring")
            _raw_configure(w, highlightthickness=ht, bd=bd)

    def focus_in(e):
        w = e.widget
        if not isinstance(w, tk.Misc):
            return
        try:
            if isinstance(w, (tk.Entry, tk.Text)) and w.winfo_class() in ("Entry", "Spinbox", "Text"):
                field(w, True)
            if time.perf_counter() - mouse["t"] < 0.4:
                return                                              # לחיצת עכבר: הרכיב כבר נראה, לא מזיזים את הדף
            p = w.master
            while isinstance(p, tk.Misc) and not isinstance(p, (tk.Toplevel, tk.Tk)):
                if isinstance(p, ScrollView):
                    p.reveal(w)
                    return
                p = p.master
        except (tk.TclError, ValueError):
            pass

    def focus_out(e):
        try:
            if isinstance(e.widget, (tk.Entry, tk.Text)):
                field(e.widget, False)
        except (tk.TclError, ValueError):
            pass
    root.bind_all("<FocusIn>", focus_in, add="+")
    root.bind_all("<FocusOut>", focus_out, add="+")

    def page(e, d):
        w = e.widget
        if not isinstance(w, tk.Misc) or isinstance(w, (tk.Text, tk.Listbox)):
            return
        p = w
        while isinstance(p, tk.Misc) and not isinstance(p, (tk.Toplevel, tk.Tk)):
            if isinstance(p, ScrollView) and p._range()[1]:
                p.yview_scroll(d, "pages")
                return
            p = p.master
        best, stack = None, [w.winfo_toplevel()]
        while stack:
            x = stack.pop()
            if isinstance(x, ScrollView) and x.winfo_viewable() and x._range()[1]:
                if best is None or x.winfo_width() * x.winfo_height() > best.winfo_width() * best.winfo_height():
                    best = x
                continue
            stack += [c for c in x.winfo_children() if not isinstance(c, tk.Toplevel)]
        if best is not None:
            best.yview_scroll(d, "pages")
    root.bind_all("<Prior>", lambda e: page(e, -1), add="+")
    root.bind_all("<Next>", lambda e: page(e, 1), add="+")
    for key in ("<Return>", "<KP_Enter>"):
        root.bind_class("Button", key, lambda e: (e.widget.invoke(), "break")[1])


# ---------------- חלונות משניים ----------------
def first_focus(win):
    """הרכיב הראשון בסדר ה-Tab של החלון (None אם אין)."""
    try:
        w = win.tk_focusNext()
        return w if w is not None and w is not win and w.winfo_toplevel() is win else None
    except (tk.TclError, KeyError):
        return None


def prepare_window(win, close=None, first=None, focus=True):
    """
    מקלדת בחלון משני: הפוקוס עובר אליו (ל-first, או לרכיב הראשון), Escape קורא ל-close, וכשהוא נסגר הפוקוס חוזר
    לרכיב שממנו נפתח. close=None: Escape לא סוגר - לחלונות ששואלים שאלת חירום, שאסור לסגור בטעות.
    focus="window": הפוקוס על החלון עצמו ולא על כפתור, כדי שהקלדה שכבר בעיצומה לא תענה על השאלה.
    """
    root = win._root()
    try:
        prev = root.focus_get()
    except (tk.TclError, KeyError):
        prev = None
    if close is not None:
        win.bind("<Escape>", lambda e: close())

    def enter():
        try:
            if not win.winfo_exists():
                return
            cur = win.focus_get()
            if cur is not None and cur is not win and cur.winfo_toplevel() is win:
                return                                              # החלון כבר בחר בעצמו
            target = win if focus == "window" else (first or first_focus(win) or win)
            target.focus_force() if focus == "window" else target.focus_set()
        except (tk.TclError, KeyError):
            pass

    def back(e):
        if e.widget is not win or prev is None:
            return

        def restore():
            try:
                now = root.focus_get()
                if prev.winfo_exists() and prev.winfo_viewable() and (now is None or now is root):
                    prev.focus_set()
            except (tk.TclError, KeyError):
                pass
        try:
            root.after_idle(restore)
        except tk.TclError:
            pass
    if focus:
        win.after(60, enter)
    win.bind("<Destroy>", back, add="+")
    return win


def place_window(win, w, h, parent=None):
    """גודל לוגי שגדל עם גודל הטקסט (רוחב עד פי 1.3), לא חורג מהמסך, וממורכז מעל החלון שפתח אותו."""
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w = min(int(w * min(_scale, 1.3)), sw - 40)
    h = min(int(h), sh - 90)
    p = parent or win.master
    try:
        top = p.winfo_toplevel()
        if top.winfo_viewable() and top.winfo_width() > 50:
            x = unpx(top.winfo_rootx()) + (unpx(top.winfo_width()) - w) // 2
            y = unpx(top.winfo_rooty()) + (unpx(top.winfo_height()) - h) // 2
        else:
            raise tk.TclError
    except (tk.TclError, AttributeError):
        x, y = (sw - w) // 2, (sh - h) // 2
    x, y = max(0, min(x, sw - w)), max(0, min(y, sh - h - 80))
    win.geometry(f"{w}x{h}+{x}+{y}")
    return w, h


def dialog(win, width, close=None, first=None, focus=True, padx=22, pady=18, bg=None):
    """
    תוכן של חלון קטן: מחזיר מסגרת, והחלון מקבל את גובה התוכן (גם בגודל הטקסט הגדול, וגם כשהתוכן משתנה). תוכן גבוה
    מהמסך נגלל. כולל prepare_window.
    """
    bg = bg or _parent_bg(win)
    outer, inner = scrollable(win, bg=bg)
    outer.pack(fill="both", expand=True)
    body = tk.Frame(inner, bg=bg)
    body.pack(fill="both", expand=True, padx=(max(0, padx - 10), padx), pady=pady)
    win.resizable(False, False)
    state = {"job": None, "h": 0, "placed": False}

    def fit():
        state["job"] = None
        try:
            h = min(unpx(inner.winfo_reqheight()) + 1, win.winfo_screenheight() - 90)
            if not state["placed"] or abs(h - state["h"]) > 1:
                state["h"] = h
                if state["placed"]:
                    # גדל אחרי שהוצג: עולה למעלה אם צריך, כדי שהכפתורים שבתחתית לא ייצאו מהמסך
                    y = max(0, min(win.winfo_y(), px(win.winfo_screenheight() - h - 80)))
                    _raw_geometry(win, f"{win.winfo_width()}x{px(h)}+{win.winfo_x()}+{y}")
                else:
                    place_window(win, width, h)
                    state["placed"] = True
        except tk.TclError:
            pass

    def soon(_e=None):
        if state["job"] is None:
            state["job"] = win.after_idle(fit)
    place_window(win, width, 200)
    state["placed"] = False
    inner.bind("<Configure>", soon, add="+")
    soon()
    prepare_window(win, close, first, focus)
    outer.bind_all_keys(win)
    return body


class Segmented(tk.Canvas):
    """
    בקר מקטעים: מסילה ו"אגודל" בצבע האקסנט שזז לבחירה (אנימציה קצרה, מבוטלת בהפחתת תנועה). options = [(value, label)],
    variable = StringVar. מקלדת: חיצים. בעברית: האפשרות הראשונה מימין. כשהמילים לא נכנסות לרוחב (טקסט גדול) -
    האפשרויות מסודרות זו מתחת לזו, במקום להיחתך.
    """

    def __init__(self, parent, options, variable, command=None, size=11, bg=None):
        bg = bg or _parent_bg(parent)
        from tkinter import font as tkfont
        self._font = F(size, "bold")
        self._f = tkfont.Font(root=parent, font=self._font)
        self._row_h = max(TARGET - 4, unpx(self._f.metrics("linespace")) + 18)
        self.options = list(options)
        self._ic = icon_px(self._f)
        self._parts = [split_icon(text) for _v, text in self.options]
        self._need = max(self._f.measure(t) + (int(self._ic * 1.4) if ic else 0) for ic, t in self._parts) + px(16)
        super().__init__(parent, width=unpx(self._need * len(self.options)) + 4, height=self._row_h, bg=bg,
                         highlightthickness=0, bd=0, takefocus=True, cursor="hand2")
        self.var, self.command, self._bg = variable, command, bg
        self._pos = None
        self._focus = False
        self._stacked = False
        self.bind("<Configure>", lambda e: self._layout())
        self.bind("<Button-1>", self._click)
        for key, d in (("<Left>", 1), ("<Down>", 1), ("<Right>", -1), ("<Up>", -1)):
            self.bind(key, lambda e, d=d: (self._step(d), "break")[1])
        self.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.var.trace_add("write", lambda *a: self._animate_to(self._index()))

    def _layout(self):
        w = self.winfo_width()
        stacked = w > 20 and self._need * len(self.options) + px(4) > w + 1
        if stacked != self._stacked:
            self._stacked = stacked
            tk.Canvas.configure(self, height=self._row_h * (len(self.options) if stacked else 1))
        self._draw()

    def _set_focus(self, v):
        self._focus = v
        self._draw()

    def _index(self):
        vals = [v for v, _ in self.options]
        return vals.index(self.var.get()) if self.var.get() in vals else 0

    def _box(self, i, w, h):
        """מלבן האפשרות ה-i (יכול להיות שבר בזמן התנועה)."""
        m, n = px(3), len(self.options)
        if self._stacked:
            sh = (h - 2 * m) / n
            return m, m + i * sh, w - m, m + (i + 1) * sh
        sw = (w - 2 * m) / n
        return w - m - (i + 1) * sw, m, w - m - i * sw, h - m            # RTL: אינדקס 0 בצד ימין

    def _click(self, e):
        self.focus_set()
        w, h = self.winfo_width(), self.winfo_height()
        for i in range(len(self.options)):
            x1, y1, x2, y2 = self._box(i, w, h)
            if x1 - px(3) <= e.x <= x2 + px(3) and y1 - px(3) <= e.y <= y2 + px(3):
                self._choose(i)
                return

    def _step(self, d):
        self._choose(max(0, min(len(self.options) - 1, self._index() + d)))

    def _choose(self, i):
        val = self.options[i][0]
        if self.var.get() != val:
            self.var.set(val)
            if self.command:
                self.command(val)

    def _animate_to(self, i):
        target = float(i)
        start = self._pos if self._pos is not None else target
        if start == target:
            self._pos = target
            self._draw()
            return

        def step(t):
            self._pos = start + (target - start) * t
            self._draw()
        animate(self, MOTION_FAST, step)

    def _draw(self):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w < 20:
            return
        if self._pos is None:
            self._pos = float(self._index())
        self.delete("all")
        track = FILL if THEME == "light" else CARD_BG_ALT
        ring = focus_on(self._bg) if self._focus else None
        x1, y1, x2, y2 = self._box(self._pos, w, h)
        if HAS_PIL:
            edge = CONTROL_BORDER if HIGH_CONTRAST else None
            ph = _photo(self, ("segtrack", w, h, track, self._bg, ring, edge),
                        lambda: pill_pil(w, h, track, self._bg, radius=px(10), border=edge, ring=ring, ring_w=px(2),
                                         inset=px(3) if ring else 0))
            self._track = ph
            self.create_image(0, 0, image=ph, anchor="nw")
            g = px(1) if not ring else px(2)
            tw, th = int(x2 - x1) - 2 * g, int(y2 - y1) - 2 * g
            if tw > 4 and th > 4:
                ph2 = _photo(self, ("segthumb", tw, th, BLUE, track),
                             lambda: pill_pil(tw, th, BLUE, track, radius=px(8)))
                self._thumb = ph2
                self.create_image(int(x1) + g, int(y1) + g, image=ph2, anchor="nw")
        else:
            self.create_rectangle(x1, y1, x2, y2, fill=BLUE, outline="")
        sel = int(round(self._pos))
        self._icons = []
        for i, (ic, text) in enumerate(self._parts):
            a, t, b, u = self._box(i, w, h)
            col = ON_ACCENT if i == sel else TEXT_SECONDARY
            cx, cy = (a + b) / 2, (t + u) / 2
            if ic:
                ph3 = icon_photo(self, ic, self._ic, col)
                self._icons.append(ph3)
                tw = self._f.measure(text)
                full = tw + int(self._ic * 1.4)
                self.create_image(int(cx + full / 2 - self._ic), int(cy - self._ic / 2), image=ph3, anchor="nw")
                cx = cx - full / 2 + tw / 2
            self.create_text(cx, cy, text=text, font=self._font, fill=col)


class TabView(tk.Frame):
    """לשוניות בתוך חלון (במקום ttk.Notebook, שמסדר משמאל לימין): בקר מקטעים מימין לשמאל, ומתחתיו העמוד הנבחר.
    tabs = [(key, label)]; self.pages[key] = Frame. select(key) מחליף. on_change(key) אחרי כל החלפה."""

    def __init__(self, parent, tabs, bg=None, on_change=None, size=11):
        bg = bg or _parent_bg(parent)
        super().__init__(parent, bg=bg)
        self.var = tk.StringVar(master=self, value=tabs[0][0])
        self.on_change = on_change
        self.bar = Segmented(self, tabs, self.var, size=size, bg=bg)
        self.bar.pack(fill="x", padx=4, pady=(0, 10))
        self.pages = {k: tk.Frame(self, bg=bg) for k, _ in tabs}
        self._shown = None
        self._show()
        self.var.trace_add("write", lambda *a: self._show())

    def _show(self):
        key = self.var.get()
        if key == self._shown or key not in self.pages:
            return
        if self._shown:
            self.pages[self._shown].pack_forget()
        self._shown = key
        self.pages[key].pack(fill="both", expand=True)
        if self.on_change:
            self.on_change(key)

    def select(self, key):
        self.var.set(key)

    def bind_ctrl_tab(self, win):
        """Ctrl+Tab / Ctrl+Shift+Tab עוברים בין הלשוניות מכל מקום בחלון."""
        def step(d):
            keys = list(self.pages)
            self.select(keys[(keys.index(self.var.get()) + d) % len(keys)])
            return "break"
        win.bind("<Control-Tab>", lambda e: step(1))
        win.bind("<Control-Shift-Tab>", lambda e: step(-1))


class FlowRow(tk.Frame):
    """שורת כפתורים מימין לשמאל שיורדת שורה כשאין מקום (טקסט גדול, חלון צר) - במקום כפתור חתוך.
    יוצרים את הכפתורים עם FlowRow כהורה, ומוסיפים אותם ב-add(). align: "right" / "center"."""

    def __init__(self, parent, gap=8, align="right", bg=None):
        super().__init__(parent, bg=bg or _parent_bg(parent), height=1)
        self._gap, self._align, self._items, self._job = px(gap), align, [], None
        self.bind("<Configure>", lambda e: self._soon())

    def add(self, widget):
        self._items.append(widget)
        widget.bind("<Configure>", lambda e: self._soon(), add="+")
        self._soon()
        return widget

    def remove(self, widget):
        if widget in self._items:
            self._items.remove(widget)
            widget.place_forget()
            self._soon()

    def _soon(self):
        if self._job is None:
            self._job = self.after_idle(self._layout)

    def _layout(self):
        self._job = None
        try:
            W = self.winfo_width()
            items = [w for w in self._items if w.winfo_exists()]
            if not items:
                return
            if W < px(40):                                  # עוד לא מוקם: לבקש את הרוחב הטבעי
                _raw_configure(self, width=sum(w.winfo_reqwidth() for w in items) + self._gap * (len(items) - 1),
                               height=max(w.winfo_reqheight() for w in items))
                return
            rows, cur, cw = [], [], 0
            for w in items:
                rw = min(W, w.winfo_reqwidth())
                if cur and cw + self._gap + rw > W + 1:
                    rows.append((cur, cw))
                    cur, cw = [], 0
                cw += rw + (self._gap if cur else 0)
                cur.append((w, rw))
            rows.append((cur, cw))
            y = 0
            for row, rw in rows:
                h = max(w.winfo_reqheight() for w, _ in row)
                x = W if self._align == "right" else (W + rw) // 2
                for w, ww in row:
                    x -= ww
                    # רוחב נקבע רק כשהרכיב רחב מהשורה; אחרת הוא חופשי לגדול כשהטקסט שלו מתחלף (ואז מסדרים שוב)
                    self.tk.call("place", "configure", w._w, "-x", x, "-y", y + (h - w.winfo_reqheight()) // 2,
                                 "-width", ww if ww < w.winfo_reqwidth() else "", "-anchor", "nw")
                    x -= self._gap
                y += h + self._gap
            if self.winfo_reqheight() != y - self._gap:
                _raw_configure(self, height=y - self._gap)
        except tk.TclError:
            pass


class Toggle(tk.Canvas):
    """מתג iOS מחובר ל-BooleanVar. ירוק + סימן V = פעיל. לחיצה/רווח/Enter; הידית מחליקה (אלא אם הופחתה תנועה)."""

    def __init__(self, parent, variable, command=None, bg=None):
        bg = bg or _parent_bg(parent)
        super().__init__(parent, width=50, height=30, bg=bg, highlightthickness=0, bd=0, takefocus=True,
                         cursor="hand2")
        self.var, self.command, self._bg = variable, command, bg
        self._pos = 1.0 if variable.get() else 0.0
        self._focus = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", lambda e: self.toggle())
        bind_activate(self, self.toggle)
        self.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.var.trace_add("write", lambda *a: self._sync())

    def _set_focus(self, v):
        self._focus = v
        self._draw()

    def toggle(self):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def _sync(self):
        target = 1.0 if self.var.get() else 0.0
        start = self._pos

        def step(t):
            self._pos = start + (target - start) * t
            self._draw()
        animate(self, MOTION_FAST, step)

    def _draw(self):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w < 10 or not HAS_PIL:
            return
        self.delete("all")
        on_col = GREEN if THEME == "light" else "#30B158"
        if HIGH_CONTRAST:
            on_col = GREEN
        off_col = CONTROL_BORDER                       # 3:1 מול הכרטיס: גם מתג כבוי נראה
        col = mix(off_col, on_col, self._pos)
        knob = "#FFFFFF" if contrast("#FFFFFF", col) >= contrast("#04120F", col) or THEME == "light" else "#04120F"
        ring = focus_on(self._bg) if self._focus else None
        ph = _photo(self, ("tgl", w, h, col, self._bg, ring),
                    lambda: pill_pil(w, h, col, self._bg, ring=ring, ring_w=px(2), inset=px(2)))
        self._t = ph
        self.create_image(0, 0, image=ph, anchor="nw")
        k = h - px(10)
        x = px(5) + (w - px(10) - k) * self._pos
        ph2 = _photo(self, ("knob", k, knob), lambda: circle_pil(k, knob))
        self._k = ph2
        self.create_image(int(x), px(5), image=ph2, anchor="nw")
        if self._pos > 0.6 and has_icon("check"):       # לא רק צבע: "פעיל" מסומן גם ב-V על הידית
            s = int(k * 0.66)
            self._v = icon_photo(self, "check", s, col)
            self.create_image(int(x) + (k - s) // 2, px(5) + (k - s) // 2, image=self._v, anchor="nw")


def toggle_row(parent, text, variable, command=None, sub=None, size=12):
    """שורת הגדרה: טקסט מימין, מתג משמאל, והסבר קצר מתחת. מחזיר את המתג."""
    bg = _parent_bg(parent)
    row = tk.Frame(parent, bg=bg)
    row.pack(fill="x", pady=(4, 2))
    sw = Toggle(row, variable, command, bg=bg)
    sw.pack(side="left", padx=(0, 6))
    lab = label(row, text, size, TEXT, anchor="e", wraplength=380)
    lab.pack(side="right", fill="x", expand=True)
    lab.bind("<Button-1>", lambda e: sw.toggle())
    lab.__dict__["_lg_click_for"] = sw
    autowrap(lab, margin=8)
    if sub:
        s = label(parent, sub, TYPE["footnote"], TEXT_MUTED, anchor="e", wraplength=420)
        s.pack(fill="x")
        autowrap(s)
    return sw


class ProgressBar(tk.Canvas):
    """פס התקדמות דק ומעוגל; set(frac) מחליק לערך החדש (טיימרים - לא במסלול שליחת ה-SOS)."""

    def __init__(self, parent, height=6, color=None, bg=None, track=None):
        bg = bg or _parent_bg(parent)
        super().__init__(parent, height=height, bg=bg, highlightthickness=0, bd=0)
        self._bg, self._color, self._track = bg, color or BLUE, track or FILL
        self._frac = 0.0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, frac, color=None, smooth=True):
        frac = max(0.0, min(1.0, float(frac)))
        if color:
            self._color = color
        start = self._frac
        if not smooth or abs(frac - start) < 0.002:
            self._frac = frac
            self._draw()
            return

        def step(t):
            self._frac = start + (frac - start) * t
            self._draw()
        animate(self, MOTION_STD, step, frames=8)

    def _draw(self):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w < 4 or not HAS_PIL:
            return
        self.delete("all")
        ph = _photo(self, ("pbt", w, h, self._track, self._bg), lambda: pill_pil(w, h, self._track, self._bg))
        self._a = ph
        self.create_image(0, 0, image=ph, anchor="nw")
        fw = int(w * self._frac)
        if fw >= h:
            ph2 = _photo(self, ("pbf", fw, h, self._color, self._track),
                         lambda: pill_pil(fw, h, self._color, self._track))
            self._b = ph2
            self.create_image(w - fw, 0, image=ph2, anchor="nw")     # RTL: מתמלא מימין


class NavItem(tk.Button):
    """פריט בסרגל הניווט: אייקון ומתחתיו שם. הנבחר: גלולה מלאה בצבע האקסנט, אייקון הפוך ושם מודגש (לא רק צבע)."""

    def __init__(self, parent, icon_name, text, command, size=11, fallback=""):
        self._icon, self._sel, self._hov = icon_name, False, False
        self._bg0 = _parent_bg(parent)
        shown = text if has_icon(icon_name) else f"{fallback}\n{text}"
        super().__init__(parent, text=shown, command=command, font=F(size), bg=self._bg0, fg=TEXT_SECONDARY, bd=0,
                         relief="flat", overrelief="flat", cursor="hand2", takefocus=True, pady=3,
                         activebackground=self._bg0, activeforeground=LINK)
        self._size = size
        bind_activate(self, command)
        self.bind("<Enter>", lambda e: self._hover(True), add="+")
        self.bind("<Leave>", lambda e: self._hover(False), add="+")
        self._paint()

    def _hover(self, v):
        self._hov = v
        self._paint()

    def set_selected(self, v):
        self._sel = v
        self._paint()

    def _paint(self):
        fg = BLUE if self._sel else TEXT_SECONDARY
        self.configure(font=F(self._size, "bold" if self._sel else None), fg=fg)
        if not has_icon(self._icon):
            return
        w, h, k = px(60), px(32), px(21)
        fill = BLUE if self._sel else hover_of(self._bg0) if self._hov else self._bg0
        col = ON_ACCENT if self._sel else TEXT_SECONDARY

        def make():
            im = pill_pil(w, h, fill, self._bg0)
            art = icon_pil(self._icon, k, col)
            im.paste(art, ((w - k) // 2, (h - k) // 2), art)
            return im
        set_image(self, ("nav", self._icon, w, h, k, fill, col, self._bg0), make, compound="top")


def icon_tile(parent, glyph, tint=None, fg=None, size=40, font_size=15):
    """אייקון בריבוע מעוגל צבעוני (כמו אייקוני ההגדרות של iOS). glyph = שם אייקון או אמוג'י שיש לו אייקון."""
    bg = _parent_bg(parent)
    tint, fg = tint or LIGHT_BLUE, fg or LINK
    s = px(size)
    name = glyph if has_icon(glyph) else split_icon(glyph)[0]
    lab = tk.Label(parent, text="" if name else glyph, font=F(font_size), fg=fg, bg=bg, bd=0)
    if HAS_PIL:
        edge = BORDER if HIGH_CONTRAST else None

        def make():
            im = pill_pil(s, s, tint, bg, radius=px(10), border=edge)
            if name:
                k = int(s * 0.52)
                art = icon_pil(name, k, fg)
                im.paste(art, ((s - k) // 2, (s - k) // 2), art)
            return im
        set_image(lab, ("tile", s, tint, bg, name, fg, edge), make, compound="center")
    return lab


def flash_feedback(label_widget, text, color=None, ms=6000):
    """משוב ברור אחרי פעולה (נשאר על המסך כמה שניות; ללא הבהוב)."""
    try:
        label_widget.configure(text=text, fg=color or GREEN)
        label_widget.after(ms, lambda: label_widget.winfo_exists() and label_widget.configure(text=""))
    except tk.TclError:
        pass


# =====================================================================================
# 8. ברירות מחדל לכל שורש Tk (שדות קלט, רשימות, תפריטים, ttk) לפי הערכה הפעילה
# =====================================================================================
def style_root(root):
    field = FIELD
    ring, inner = px(1), px(6)            # מסגרת דקה; בפוקוס היא מתעבה על חשבון הריפוד הפנימי (_install_keyboard)
    _install_keyboard(root)
    opts = {
        "*Entry.background": field, "*Entry.foreground": TEXT, "*Entry.insertBackground": TEXT,
        "*Entry.selectBackground": BLUE, "*Entry.selectForeground": ON_ACCENT, "*Entry.relief": "flat",
        "*Entry.borderWidth": inner, "*Entry.insertWidth": px(2),
        "*Entry.highlightThickness": ring, "*Entry.highlightColor": FOCUS,
        "*Entry.highlightBackground": CONTROL_BORDER,
        "*Entry.disabledBackground": FILL, "*Entry.readonlyBackground": FILL,
        "*Spinbox.background": field, "*Spinbox.foreground": TEXT, "*Spinbox.insertBackground": TEXT,
        "*Spinbox.buttonBackground": CARD_BG_ALT, "*Spinbox.relief": "flat",
        "*Spinbox.borderWidth": inner, "*Spinbox.insertWidth": px(2),
        "*Spinbox.highlightThickness": ring, "*Spinbox.highlightColor": FOCUS,
        "*Spinbox.highlightBackground": CONTROL_BORDER,
        "*Text.background": field, "*Text.foreground": TEXT, "*Text.insertBackground": TEXT,
        "*Text.insertWidth": px(2), "*Text.relief": "flat", "*Text.borderWidth": inner,
        "*Text.highlightThickness": ring, "*Text.highlightColor": FOCUS,
        "*Text.highlightBackground": CONTROL_BORDER,
        "*Text.selectBackground": BLUE, "*Text.selectForeground": ON_ACCENT,
        "*Listbox.background": field, "*Listbox.foreground": TEXT, "*Listbox.selectBackground": BLUE,
        "*Listbox.selectForeground": ON_ACCENT,
        "*Checkbutton.selectColor": field,
        "*Checkbutton.activeForeground": TEXT, "*Radiobutton.selectColor": field,
        "*Radiobutton.activeForeground": TEXT,
        "*Menubutton.background": CARD_BG_ALT, "*Menubutton.foreground": TEXT, "*Menubutton.relief": "flat",
        "*Menubutton.activeBackground": FILL, "*Menubutton.activeForeground": TEXT,
        "*Menubutton.highlightThickness": 0, "*Menubutton.borderWidth": 0,
        "*Menu.background": CARD_BG, "*Menu.foreground": TEXT, "*Menu.activeBackground": BLUE,
        "*Menu.activeForeground": ON_ACCENT, "*Scale.troughColor": FILL, "*Scale.background": CARD_BG,
        "*Scale.foreground": TEXT, "*Scale.activeBackground": BLUE,
        "*Scale.highlightThickness": px(2), "*Scale.highlightColor": FOCUS, "*Scale.highlightBackground": CARD_BG,
        "*Toplevel.background": BG,
    }
    for k, v in opts.items():
        root.option_add(k, v, 60)
    try:
        from tkinter import ttk
        st = ttk.Style(root)
        if st.theme_use() not in ("clam",):
            st.theme_use("clam")
        st.configure(".", background=BG, foreground=TEXT, fieldbackground=field, bordercolor=BORDER,
                     lightcolor=BORDER, darkcolor=BORDER, troughcolor=FILL, focuscolor=FOCUS, font=F(11))
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(px(6), px(6), px(6), 0))
        st.configure("TNotebook.Tab", background=CARD_BG_ALT, foreground=TEXT_SECONDARY, padding=(px(14), px(7)),
                     borderwidth=0, font=F(11, "bold"))
        st.map("TNotebook.Tab", background=[("selected", BLUE)], foreground=[("selected", ON_ACCENT)])
        st.configure("TFrame", background=BG)
        st.configure("TCombobox", fieldbackground=field, background=field, foreground=TEXT, padding=px(6),
                     arrowcolor=TEXT_SECONDARY, arrowsize=px(14), bordercolor=CONTROL_BORDER, lightcolor=field,
                     darkcolor=field, selectbackground=field, selectforeground=TEXT, insertcolor=TEXT)
        st.map("TCombobox", fieldbackground=[("readonly", field)], foreground=[("readonly", TEXT)],
               selectbackground=[("readonly", field)], selectforeground=[("readonly", TEXT)],
               bordercolor=[("focus", FOCUS)], lightcolor=[("focus", FOCUS)], darkcolor=[("focus", FOCUS)],
               background=[("active", LIGHT_BLUE), ("readonly", field)])
        fam, pts = F(11)[:2]
        root.option_add("*TCombobox*Listbox.font", "{%s} %d" % (fam, pts), 60)
        root.option_add("*TCombobox*Listbox.justify", "right", 60)
        st.configure("Vertical.TScrollbar", background=CARD_BG_ALT, troughcolor=BG, arrowcolor=TEXT_MUTED)
        st.configure("TProgressbar", background=BLUE, troughcolor=FILL)
    except Exception:  # noqa: BLE001
        pass


# =====================================================================================
# 9. תיבות סימון ולחצני בחירה חדים: המחוון המובנה של Tk ב-Windows הוא ~13 פיקסלים קבועים - במסך 4K ב-250%
#    הוא זעיר (נמדד בצילום מסך). מחליפים אותו בתמונה (Pillow) בגודל DPI: ריבוע מעוגל / עיגול בכחול האקסנט.
# =====================================================================================
def _check_pil(s, on_, kind, bg):
    gap = px(7)
    W, H = (s + gap) * SS, s * SS
    im = Image.new("RGB", (W, H), _rgb(bg))
    d = ImageDraw.Draw(im)
    x0 = gap * SS
    box = (x0 + SS, SS, W - SS, H - SS)
    edge = CONTROL_BORDER
    fill = BLUE if on_ else (CARD_BG if THEME == "light" else "#0A181B")
    bw = max(1, int(px(1.6) * SS))
    if kind == "radio":
        d.ellipse(box, fill=_rgb(BLUE if on_ else edge))
        if not on_:
            d.ellipse((box[0] + bw, box[1] + bw, box[2] - bw, box[3] - bw), fill=_rgb(fill))
        else:
            c = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            r = (box[2] - box[0]) * 0.2
            d.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), fill=_rgb(ON_ACCENT))
    else:
        r = (box[2] - box[0]) * 0.24
        d.rounded_rectangle(box, radius=r, fill=_rgb(BLUE if on_ else edge))
        if not on_:
            d.rounded_rectangle((box[0] + bw, box[1] + bw, box[2] - bw, box[3] - bw), radius=max(0, r - bw),
                                fill=_rgb(fill))
        else:
            w = box[2] - box[0]
            pts = [(box[0] + w * 0.24, box[1] + w * 0.52), (box[0] + w * 0.43, box[1] + w * 0.70),
                   (box[0] + w * 0.77, box[1] + w * 0.32)]
            d.line(pts, fill=_rgb(ON_ACCENT), width=max(1, int(w * 0.13)), joint="curve")
    return im.resize((s + gap, s), Image.LANCZOS)


def style_check(widget, kind="check"):
    """מחוון חד בגודל DPI לתיבת סימון / לחצן בחירה קיים (המשתנה, הפקודה והטקסט לא משתנים)."""
    if not HAS_PIL:
        return
    bg = _parent_bg(widget)
    s = px(18)
    off = _photo(widget, ("chk", kind, 0, s, bg, THEME, HIGH_CONTRAST), lambda: _check_pil(s, False, kind, bg))
    onp = _photo(widget, ("chk", kind, 1, s, bg, THEME, HIGH_CONTRAST), lambda: _check_pil(s, True, kind, bg))
    widget.__dict__["_lg_chk"] = (off, onp)
    _raw_configure(widget, image=off, selectimage=onp, indicatoron=0, compound="right", relief="flat",
                   offrelief="flat", overrelief="flat", bd=0, selectcolor=bg, activebackground=bg,
                   activeforeground=TEXT, cursor="hand2", highlightthickness=px(2), highlightbackground=bg,
                   highlightcolor=focus_on(bg))


def _install_checks():
    if getattr(tk, "_lg_checks", False):
        return
    tk._lg_checks = True
    for cls, kind in ((tk.Checkbutton, "check"), (tk.Radiobutton, "radio")):
        orig = cls.__init__

        def __init__(self, master=None, cnf=None, _o=orig, _k=kind, **kw):
            _o(self, master, cnf, **kw)
            if kw.get("indicatoron") in (0, False) or "image" in kw:
                return
            try:
                style_check(self, _k)
            except Exception:  # noqa: BLE001 - מראה בלבד
                pass
        cls.__init__ = __init__


_install_checks()


def _install_buttons():
    """כל tk.Button ותפריט בחירה שנבנה ישירות (לא דרך big_button) מקבל טבעת פוקוס נראית על הרקע שלו."""
    if getattr(tk, "_lg_btn", False):
        return
    tk._lg_btn = True
    orig = tk.Button.__init__

    def button_init(self, master=None, cnf=None, **kw):
        orig(self, master, cnf, **kw)
        if not getattr(self, "_lg_pill", False) and "highlightthickness" not in kw:
            bg = _parent_bg(self.master)
            _raw_configure(self, highlightthickness=px(2), highlightbackground=bg, highlightcolor=focus_on(bg))
    tk.Button.__init__ = button_init
    orig_menu = tk.OptionMenu.__init__

    def menu_init(self, master, variable, value, *values, **kw):
        orig_menu(self, master, variable, value, *values, **kw)
        bg = _parent_bg(master)
        _raw_configure(self, indicatoron=0, relief="flat", bd=0, padx=px(10), pady=px(8), bg=FIELD, fg=TEXT,
                       font=F(11), activebackground=LIGHT_BLUE, activeforeground=TEXT, cursor="hand2", takefocus=1,
                       highlightthickness=px(1), highlightbackground=CONTROL_BORDER, highlightcolor=FOCUS)
        _raw_configure(self["menu"], font=F(11), bd=0, activeborderwidth=px(3))
        if has_icon("chevron_down"):
            s = px(14)
            ph = _photo(self, ("omenu", s, TEXT_SECONDARY), lambda: icon_strip("chevron_down", s, TEXT_SECONDARY, 0, s, s))
            self.__dict__["_lg_img"] = ph
            _raw_configure(self, image=ph, compound="left")
        self.bind("<FocusIn>", lambda e: _raw_configure(self, highlightbackground=bg, highlightthickness=px(2),
                                                        padx=px(9), pady=px(7)), add="+")
        self.bind("<FocusOut>", lambda e: _raw_configure(self, highlightbackground=CONTROL_BORDER,
                                                         highlightthickness=px(1), padx=px(10), pady=px(8)), add="+")
        self.bind("<Return>", lambda e: (self.event_generate("<space>"), "break")[1])
    tk.OptionMenu.__init__ = menu_init


_install_buttons()
