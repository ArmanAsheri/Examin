"""Shared UI components: labels, inputs, tables, dialogs, date picker, etc."""
import os
import tkinter as tk
from datetime import datetime, timedelta

import customtkinter as ctk
from PIL import Image

from . import dates
from . import theme as T
from .layout import D
from .db import now
from .fa import fa, shorten, wrap_lines

_images = {}


def load_image(name, size):
    key = (name, size)
    if key not in _images:
        img = Image.open(os.path.join(T.ASSETS, name))
        _images[key] = ctk.CTkImage(light_image=img, dark_image=img, size=size)
    return _images[key]


# ----------------------------------------------------------------------------- Labels
class FaLabel(ctk.CTkLabel):
    """Label. With wrap=True the text is broken into lines by its real width."""

    def __init__(self, master, text="", size=15, bold=False, color=None, wrap=False,
                 anchor=None, justify=None, **kw):
        anchor = anchor or D.A_START
        justify = justify or D.JUSTIFY
        self._raw, self._wrap, self._lastw = text, wrap, 0
        self._fnt = T.font(size, bold)
        super().__init__(master, text=fa(text), font=self._fnt, text_color=color or T.TEXT,
                         anchor=anchor, justify=justify, **kw)
        if wrap:
            self.bind("<Configure>", self._on_cfg, add="+")

    def set(self, text, color=None):
        self._raw = text
        if color:
            self.configure(text_color=color)
        self._render()

    def _render(self):
        if self._wrap and self._lastw > 40:
            lines = wrap_lines(self._raw, self._fnt, self._lastw - 14)
            self.configure(text="\n".join(fa(l) for l in lines))
        else:
            self.configure(text=fa(self._raw))

    def _on_cfg(self, _e):
        w = self.winfo_width()
        if abs(w - self._lastw) > 6:
            self._lastw = w
            self._render()


def Title(master, text, size=24, **kw):
    return FaLabel(master, text, size=size, bold=True, **kw)


def Muted(master, text, size=14, **kw):
    return FaLabel(master, text, size=size, color=T.MUTED, **kw)


# ----------------------------------------------------------------------------- Buttons
def Button(master, text, command=None, kind="primary", width=None, height=40, size=15, **kw):
    styles = {
        "primary": dict(fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER, text_color="white", border_width=0),
        "blue": dict(fg_color=T.BLUE, hover_color=T.BLUE_HOVER, text_color="white", border_width=0),
        "secondary": dict(fg_color="transparent", hover_color=T.CARD_ALT, text_color=T.TEXT,
                          border_width=1, border_color=T.BORDER),
        "danger": dict(fg_color=("#DC2626", "#B91C1C"), hover_color=("#B91C1C", "#991B1B"),
                       text_color="white", border_width=0),
        "success": dict(fg_color=("#16A34A", "#15803D"), hover_color=("#15803D", "#166534"),
                        text_color="white", border_width=0),
        "ghost": dict(fg_color="transparent", hover_color=T.CARD_ALT, text_color=T.TEXT, border_width=0),
    }
    opts = dict(styles[kind])
    opts.update(kw)
    if width:
        opts["width"] = width
    b = ctk.CTkButton(master, text=fa(text), command=command, height=height, corner_radius=10,
                      font=T.font(size, True), **opts)
    b.raw_text = text
    return b


def set_button_text(btn, text):
    btn.raw_text = text
    btn.configure(text=fa(text))


# ----------------------------------------------------------------------------- Inputs
_IGNORED_KEYS = ("Shift", "Control", "Alt", "Caps", "Num", "Scroll", "Meta", "Super", "ISO_Level")


class _FaInputMixin:
    """Shared input logic: the real text is kept in _buf and the prepared version is displayed."""

    def _init_buffer(self, max_len=None, multiline=False):
        self._buf = ""
        self._all = False
        self._max = max_len
        self._multiline = multiline

    def _is_disabled(self):
        return False

    def _handle_key(self, e):
        if self._is_disabled():
            return "break"
        ks, ctrl = e.keysym, bool(e.state & 0x4)
        if ks.startswith(_IGNORED_KEYS):
            return None
        if ctrl:
            k = ks.lower()
            if k == "a":
                self._all = True
                self._highlight()
                return "break"
            if k == "v":
                try:
                    self._insert(self.clipboard_get())
                except tk.TclError:
                    pass
                return "break"
            if k in ("c", "x"):
                self.clipboard_clear()
                self.clipboard_append(self._buf)
                if k == "x":
                    self._set(""); self._render()
                return "break"
            if ks == "BackSpace":
                self._set(self._buf.rstrip().rsplit(" ", 1)[0] if " " in self._buf.rstrip() else "")
                self._render()
                return "break"
            return None
        if ks in ("Tab", "ISO_Left_Tab", "Escape"):
            return None
        if ks in ("Return", "KP_Enter"):
            if self._multiline:
                self._insert("\n")
                return "break"
            return None
        if ks == "BackSpace":
            self._set("" if self._all else self._buf[:-1])
            self._render()
            return "break"
        if ks == "Delete":
            if self._all:
                self._set(""); self._render()
            return "break"
        if len(ks) > 1 and e.char == "":  # arrows, Home, End, ...
            return "break"
        if e.char and (ord(e.char[0]) >= 32 or e.char in "\t"):
            self._insert(e.char)
            return "break"
        return None

    def _set(self, value):
        self._buf = value
        self._all = False

    def _insert(self, s):
        base = "" if self._all else self._buf
        if not self._multiline:
            s = s.replace("\n", " ").replace("\r", "")
        else:
            s = s.replace("\r", "")
        new = base + s
        if self._max:
            new = new[: self._max]
        self._set(new)
        self._render()

    def get(self):
        return self._buf.strip()


class FaEntry(_FaInputMixin, ctk.CTkEntry):
    """Single-line text input."""

    def __init__(self, master, width=260, height=42, max_len=None, on_enter=None, on_change=None, **kw):
        kw.setdefault("font", T.font(16))
        kw.setdefault("fg_color", T.INPUT_BG)
        kw.setdefault("border_color", T.BORDER)
        kw.setdefault("text_color", T.TEXT)
        super().__init__(master, width=width, height=height, corner_radius=10, **kw)
        self._init_buffer(max_len)
        self._on_change = on_change
        self._entry.configure(justify=D.JUSTIFY)
        self._entry.bind("<Key>", self._handle_key)
        if on_enter:
            self._entry.bind("<Return>", lambda _e: on_enter())

    def _is_disabled(self):
        return str(self._entry.cget("state")) == "disabled"

    def _highlight(self):
        self._entry.select_range(0, "end")

    def _render(self):
        self._entry.delete(0, "end")
        self._entry.insert(0, fa(self._buf))
        self._entry.configure(justify="left")
        self._entry.icursor("end")
        self._entry.xview_moveto(1)
        if self._on_change:
            self._on_change()

    def set(self, text):
        self._set(text or "")
        self._render()

    def clear(self):
        self.set("")

    def focus_entry(self):
        self._entry.focus_set()


class LtrEntry(ctk.CTkEntry):
    """Plain input (username, password, class code, numbers)."""

    def __init__(self, master, width=260, height=42, on_enter=None, **kw):
        kw.setdefault("font", T.font(16))
        kw.setdefault("fg_color", T.INPUT_BG)
        kw.setdefault("border_color", T.BORDER)
        kw.setdefault("text_color", T.TEXT)
        if kw.get("placeholder_text"):
            kw["placeholder_text"] = fa(kw["placeholder_text"])
        super().__init__(master, width=width, height=height, corner_radius=10, **kw)
        if on_enter:
            self._entry.bind("<Return>", lambda _e: on_enter())

    def set(self, text):
        self.delete(0, "end")
        self.insert(0, text or "")

    def clear(self):
        self.delete(0, "end")

    def focus_entry(self):
        self._entry.focus_set()


class FaText(_FaInputMixin, ctk.CTkTextbox):
    """Multi-line text input (for question text)."""

    def __init__(self, master, height=110, width=400, **kw):
        kw.setdefault("fg_color", T.INPUT_BG)
        kw.setdefault("border_color", T.BORDER)
        kw.setdefault("text_color", T.TEXT)
        self._fnt = T.font(16)
        super().__init__(master, height=height, width=width, corner_radius=10, border_width=2,
                         font=self._fnt, wrap="none", **kw)
        self._init_buffer(None, multiline=True)
        self._tb = self._textbox
        self._tb.bind("<Key>", self._handle_key)
        self._tb.bind("<Configure>", lambda _e: self._render(), add="+")
        self._tb.bind("<Button-1>", lambda _e: (self._tb.focus_set(), "break")[1])
        self._lastw = 0

    def _highlight(self):
        self._tb.tag_add("sel", "1.0", "end")

    def _render(self):
        w = max(self._tb.winfo_width() - 30, 140)
        lines = []
        for para in self._buf.split("\n"):
            lines += wrap_lines(para, self._fnt, w)
        self._tb.configure(state="normal")
        self._tb.delete("1.0", "end")
        self._tb.insert("1.0", "\n".join(fa(l) for l in lines))
        self._tb.tag_configure("r", justify=D.JUSTIFY)
        self._tb.tag_add("r", "1.0", "end")
        self._tb.mark_set("insert", f"{len(lines)}.0")
        self._tb.see("insert")

    def set(self, text):
        self._set(text or "")
        self._render()

    def clear(self):
        self.set("")


class FaOptionMenu(ctk.CTkOptionMenu):
    """Drop-down menu that shows a label and returns the real value (e.g. an id).
    items: a list of (label, value) or plain text."""

    def __init__(self, master, items, command=None, width=240, height=40, **kw):
        self._cmd = command
        self._items = []
        self._labels = {}
        kw.setdefault("fg_color", T.INPUT_BG)
        kw.setdefault("button_color", T.PURPLE)
        kw.setdefault("button_hover_color", T.PURPLE_HOVER)
        kw.setdefault("text_color", T.TEXT)
        kw.setdefault("dropdown_fg_color", T.CARD)
        kw.setdefault("dropdown_text_color", T.TEXT)
        kw.setdefault("dropdown_hover_color", T.CARD_ALT)
        super().__init__(master, values=["—"], command=self._changed, width=width, height=height,
                         corner_radius=10, font=T.font(15), dropdown_font=T.font(15), anchor=D.A_START, **kw)
        self.set_items(items)

    def set_items(self, items):
        self._items = [(i, i) if not isinstance(i, tuple) else i for i in items]
        self._labels = {fa(l): v for l, v in self._items}
        self.configure(values=[fa(l) for l, _ in self._items] or [fa("— none —")])
        if self._items:
            super().set(fa(self._items[0][0]))
        else:
            super().set(fa("— none —"))

    def _changed(self, shown):
        if self._cmd:
            self._cmd(self._labels.get(shown))

    def value(self):
        return self._labels.get(super().get())

    def select(self, value):
        for label, v in self._items:
            if v == value:
                super().set(fa(label))
                return


def Check(master, text, variable=None, command=None, **kw):
    return ctk.CTkCheckBox(master, text=fa(text), variable=variable, command=command, font=T.font(15),
                           text_color=T.TEXT, fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER,
                           border_color=T.BORDER, **kw)


def Switch(master, text, variable=None, command=None, **kw):
    return ctk.CTkSwitch(master, text=fa(text), variable=variable, command=command, font=T.font(15),
                         text_color=T.TEXT, progress_color=T.PURPLE, **kw)


def Field(master, label, widget_factory, hint=None, fill=None):
    """One form row: label on top, input below.
    widget_factory can be an already-built widget (with the same master) or a function that builds it."""
    box = ctk.CTkFrame(master, fg_color="transparent")
    FaLabel(box, label, size=14, bold=True, color=T.MUTED).pack(anchor=D.A_START, pady=(0, 4))
    w = widget_factory(box)
    if w.master is box:
        w.pack(anchor=D.A_START, fill=fill)
    else:
        w.pack(in_=box, anchor=D.A_START, fill=fill)
        w.lift(box)
    if hint:
        FaLabel(box, hint, size=12, color=T.MUTED).pack(anchor=D.A_START, pady=(3, 0))
    box.widget = w
    return box


# ----------------------------------------------------------------------------- Cards
def Card(master, **kw):
    kw.setdefault("fg_color", T.CARD)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", T.BORDER)
    kw.setdefault("corner_radius", 14)
    return ctk.CTkFrame(master, **kw)


def Chip(master, text, fg=None, bg=None, size=13, **kw):
    return ctk.CTkLabel(master, text=fa(text), font=T.font(size, True), text_color=fg or T.TEXT,
                        fg_color=bg or T.CARD_ALT, corner_radius=8, padx=10, pady=3, **kw)


class StatCard(ctk.CTkFrame):
    def __init__(self, master, title, value, accent=None, sub=None):
        super().__init__(master, fg_color=T.CARD, border_width=1, border_color=T.BORDER, corner_radius=14)
        bar = ctk.CTkFrame(self, fg_color=accent or T.PURPLE, height=4, corner_radius=2)
        bar.pack(fill="x", padx=14, pady=(10, 0))
        self.value = FaLabel(self, str(value), size=30, bold=True, color=accent or T.TEXT)
        self.value.pack(anchor=D.A_START, padx=16, pady=(8, 0))
        FaLabel(self, title, size=14, color=T.MUTED).pack(anchor=D.A_START, padx=16, pady=(0, 2 if sub else 12))
        if sub:
            FaLabel(self, sub, size=12, color=T.MUTED).pack(anchor=D.A_START, padx=16, pady=(0, 10))


def Banner(master, text, kind="info"):
    colors = {"info": (T.BLUE, T.BLUE_BG), "warn": (T.YELLOW, T.YELLOW_BG),
              "danger": (T.RED, T.RED_BG), "success": (T.GREEN, T.GREEN_BG)}
    fg, bg = colors[kind]
    f = ctk.CTkFrame(master, fg_color=bg, corner_radius=12)
    FaLabel(f, text, size=14, bold=True, color=fg, wrap=True).pack(fill="x", padx=14, pady=10)
    return f


def fmt_score(v):
    if v is None:
        return "—"
    return f"{v:.2f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))


def score_chip(master, avg, size=13):
    fg, bg = T.grade_colors(avg)
    return Chip(master, fmt_score(avg) if avg is not None else "—", fg=fg, bg=bg, size=size)


# ----------------------------------------------------------------------------- Table
class DataTable(ctk.CTkFrame):
    """Data table.
    columns: [(title, weight)]; cells: plain text, ("chip", text, text color, background),
    ("score", number), ("buttons", [(text, function, kind)])"""

    def __init__(self, master, columns, empty_text="Nothing to show.", **kw):
        super().__init__(master, fg_color=T.CARD, border_width=1, border_color=T.BORDER, corner_radius=14, **kw)
        self.columns = columns
        self.empty_text = empty_text
        self.n = len(columns)
        for i, (_, weight) in enumerate(columns):
            self.grid_columnconfigure(D.col(i, self.n), weight=weight, minsize=40 + weight * 18)
        self._cells = []
        self.set_rows([])

    def _gc(self, i):
        return D.col(i, self.n)

    def set_rows(self, rows):
        for w in self._cells:
            w.destroy()
        self._cells = []
        for i, (title, _) in enumerate(self.columns):
            lab = FaLabel(self, title, size=14, bold=True, color=T.MUTED, fg_color=T.HEAD_ROW, corner_radius=0,
                          padx=10, pady=9)
            lab.grid(row=0, column=self._gc(i), sticky="nsew")
            self._cells.append(lab)
        self._fit_pending = True
        self.after_idle(self._fit_columns)
        if not rows:
            lab = FaLabel(self, self.empty_text, size=15, color=T.MUTED, anchor="center", justify="center")
            lab.grid(row=1, column=0, columnspan=self.n, sticky="nsew", pady=28)
            self._cells.append(lab)
            return
        for r, row in enumerate(rows, 1):
            bg = T.ROW_A if r % 2 else T.ROW_B
            for i, cell in enumerate(row):
                w = self._make_cell(cell, bg)
                w.grid(row=r, column=self._gc(i), sticky="nsew")
                self._cells.append(w)

    def _fit_columns(self):
        """Columns never shrink below their content (so text is never clipped)."""
        if not self.winfo_exists():
            return
        need = {}
        for w in self._cells:
            info = w.grid_info()
            if not info or int(info.get("columnspan", 1)) > 1:
                continue
            c = int(info["column"])
            need[c] = max(need.get(c, 0), w.winfo_reqwidth())
        for i, (_, weight) in enumerate(self.columns):
            c = D.col(i, self.n)
            self.grid_columnconfigure(c, weight=weight, minsize=need.get(c, 40))

    def _make_cell(self, cell, bg):
        if isinstance(cell, tuple):
            kind = cell[0]
            f = ctk.CTkFrame(self, fg_color=bg, corner_radius=0)
            if kind == "chip":
                Chip(f, cell[1], fg=cell[2], bg=cell[3]).pack(anchor=D.A_START, padx=10, pady=6)
            elif kind == "score":
                score_chip(f, cell[1]).pack(anchor=D.A_START, padx=10, pady=6)
            elif kind == "buttons":
                for text, cmd, k in cell[1]:
                    Button(f, text, cmd, kind=k, height=30, size=13,
                           width=max(64, 24 + 8 * len(text))).pack(side=D.START, padx=5, pady=5)
            return f
        return FaLabel(self, str(cell), size=14, fg_color=bg, corner_radius=0, padx=8, pady=8)


# ----------------------------------------------------------------------------- Dialogs
class Dialog(ctk.CTkToplevel):
    def __init__(self, app, title, width=520, height=360):
        super().__init__(app)
        self.app = app
        self.title("Examin")
        self.configure(fg_color=T.BG)
        self.transient(app)
        self.resizable(False, False)
        x = app.winfo_rootx() + (app.winfo_width() - width) // 2
        y = app.winfo_rooty() + max(30, (app.winfo_height() - height) // 3)
        self.geometry(f"{width}x{height}+{max(x, 0)}+{max(y, 0)}")
        head = ctk.CTkFrame(self, fg_color=T.HEADER_BG, corner_radius=0, height=46)
        head.pack(fill="x")
        head.pack_propagate(False)
        ctk.CTkLabel(head, text="", image=load_image("wordmark.png", (76, 17))).pack(side=D.END, padx=14)
        FaLabel(head, title, size=16, bold=True, color="white").pack(side=D.START, padx=16)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=20, pady=16)
        self.result = None
        self.after(60, self._grab)
        self.bind("<Escape>", lambda _e: self.destroy())

    def _grab(self):
        try:
            self.grab_set()
            self.focus_set()
        except tk.TclError:
            pass


def confirm(app, title, message, ok_text="Yes, do it", danger=False):
    d = Dialog(app, title, 480, 250)
    FaLabel(d.body, message, size=15, wrap=True).pack(fill="x", pady=(6, 14))
    row = ctk.CTkFrame(d.body, fg_color="transparent")
    row.pack(side="bottom", fill="x")

    def done(v):
        d.result = v
        d.destroy()

    Button(row, ok_text, lambda: done(True), kind="danger" if danger else "primary", width=150).pack(side=D.START)
    Button(row, "Cancel", lambda: done(False), kind="secondary", width=110).pack(side=D.START, padx=10)
    app.wait_window(d)
    return bool(d.result)


def notify(app, title, message, kind="info"):
    d = Dialog(app, title, 480, 240)
    color = {"info": T.BLUE, "error": T.RED, "success": T.GREEN, "warn": T.YELLOW}[kind]
    FaLabel(d.body, message, size=15, wrap=True, color=color if kind != "info" else T.TEXT).pack(fill="x", pady=(6, 14))
    Button(d.body, "OK", d.destroy, width=110).pack(side="bottom", anchor=D.A_START)
    app.wait_window(d)


# ----------------------------------------------------------------------------- Date and time
class DateTimeField(ctk.CTkFrame):
    """Date and time picker. If optional, it is switched on/off with a toggle. get() returns an ISO date string."""

    def __init__(self, master, label, enabled=False, initial=None):
        super().__init__(master, fg_color="transparent")
        self.var = tk.BooleanVar(value=enabled)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        Switch(top, label, variable=self.var, command=self._toggle).pack(side=D.START)
        self.row = ctk.CTkFrame(self, fg_color="transparent")
        self.row.pack(fill="x", pady=(6, 0))
        dt = initial or (now() + timedelta(minutes=(5 - now().minute % 5)))
        jy, jm, jd, hh, mm = dt.year, dt.month, dt.day, dt.hour, dt.minute
        years = [str(y) for y in range(jy - 1, jy + 4)]
        self.year = FaOptionMenu(self.row, years, width=90)
        self.month = FaOptionMenu(self.row, [(dates.MONTHS[i], i + 1) for i in range(12)], width=120)
        self.day = FaOptionMenu(self.row, [(str(d), d) for d in range(1, 32)], width=76)
        self.hour = FaOptionMenu(self.row, [(f"{h:02d}", h) for h in range(24)], width=76)
        self.minute = FaOptionMenu(self.row, [(f"{m:02d}", m) for m in range(0, 60, 5)], width=76)
        self.year.select(str(jy)); self.month.select(jm); self.day.select(jd)
        self.hour.select(hh); self.minute.select(mm - mm % 5)
        for w in (self.year, self.month, self.day):
            w.pack(side=D.START, padx=D.pad(0, 6))
        FaLabel(self.row, "Hour", size=14, color=T.MUTED).pack(side=D.START, padx=D.pad(8, 6))
        self.hour.pack(side=D.START, padx=D.pad(0, 4))
        FaLabel(self.row, ":", size=16, bold=True).pack(side=D.START, padx=2)
        self.minute.pack(side=D.START, padx=D.pad(4, 0))
        self._toggle()

    def _toggle(self):
        state = "normal" if self.var.get() else "disabled"
        for w in (self.year, self.month, self.day, self.hour, self.minute):
            w.configure(state=state)

    def get(self):
        if not self.var.get():
            return None
        import calendar
        y, mo = int(self.year.value()), self.month.value()
        d = min(self.day.value(), calendar.monthrange(y, mo)[1])
        dt = datetime(y, mo, d, self.hour.value(), self.minute.value())
        return dt.strftime("%Y-%m-%d %H:%M:%S")

    def set(self, iso_value):
        dt = dates.parse(iso_value) if iso_value else None
        self.var.set(bool(dt))
        if dt:
            jy, jm, jd, hh, mm = dt.year, dt.month, dt.day, dt.hour, dt.minute
            self.year.configure(values=[str(y) for y in range(jy - 1, jy + 4)])
            self.year._items = [(str(y), str(y)) for y in range(jy - 1, jy + 4)]
            self.year._labels = {fa(l): v for l, v in self.year._items}
            self.year.select(str(jy)); self.month.select(jm); self.day.select(jd)
            self.hour.select(hh); self.minute.select(mm - mm % 5)
        self._toggle()


def format_seconds(s):
    s = max(0, int(s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


__all__ = [n for n in dir() if not n.startswith("_")]
