"""Base class for all pages."""
import customtkinter as ctk

from . import dates
from . import theme as T
from .layout import D
from .layout import D
from .widgets import Banner, Card, FaLabel, Muted, Title, Button


class View(ctk.CTkFrame):
    def __init__(self, app, parent, **params):
        super().__init__(parent, fg_color="transparent")
        self.app, self.db, self.user, self.params = app, app.db, app.user, params
        self.build()

    def build(self):
        raise NotImplementedError

    def page(self, title, subtitle=None, scroll=True, actions=None):
        """Builds the page title and returns the (scrollable) body."""
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=26, pady=(10, 6))
        text = ctk.CTkFrame(head, fg_color="transparent")
        text.pack(side=D.START)
        Title(text, title).pack(anchor=D.A_START)
        if subtitle:
            Muted(text, subtitle).pack(anchor=D.A_START, pady=(2, 0))
        if actions:
            bar = ctk.CTkFrame(head, fg_color="transparent")
            bar.pack(side=D.END)
            for a in actions:
                a(bar).pack(side=D.END, padx=4)
        if scroll:
            body = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=T.BORDER)
            body.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        else:
            body = ctk.CTkFrame(self, fg_color="transparent")
            body.pack(fill="both", expand=True, padx=26, pady=(0, 12))
        return body

    def section(self, parent, title, subtitle=None):
        """A card with a title; the card itself is returned (put the content inside it)."""
        card = Card(parent)
        card.pack(fill="x", padx=10, pady=8)
        FaLabel(card, title, size=17, bold=True).pack(anchor=D.A_START, padx=18, pady=(14, 0 if subtitle else 8))
        if subtitle:
            FaLabel(card, subtitle, size=13, color=T.MUTED, wrap=True).pack(fill="x", padx=18, pady=(2, 8))
        return card

    def toast(self, text, kind="success"):
        self.app.toast(text, kind)

    def go(self, name, **params):
        self.app.navigate(name, **params)

    def reload(self):
        self.app.refresh()




def class_items(db, with_all=False):
    items = [(c["name"], c["id"]) for c in db.list_classes()]
    if with_all:
        items.insert(0, ("All classes", None))
    return items


def timing_lines(e):
    """Summary of an exam's timing settings for display in tables."""
    lines = []
    if e["start_at"] or e["end_at"]:
        a = dates.fmt_datetime(e["start_at"]) if e["start_at"] else "—"
        b = dates.fmt_datetime(e["end_at"]) if e["end_at"] else "—"
        lines.append(f"Window: {a}  to  {b}")
    if e["total_seconds"]:
        lines.append(f"Total time: {e['total_seconds'] // 60} minutes")
    if e["per_question_seconds"]:
        lines.append(f"Per question: {e['per_question_seconds']} seconds")
    return lines or ["No time limit"]
