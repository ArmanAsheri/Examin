"""Login page and student account activation."""
import customtkinter as ctk

from . import theme as T
from .layout import D
from .db import ExaminError
from .fa import fa
from .widgets import Button, Card, FaLabel, LtrEntry, Muted, Title, load_image


class LoginScreen(ctk.CTkFrame):
    def __init__(self, app, parent):
        super().__init__(parent, fg_color="transparent")
        self.app, self.db = app, app.db
        self.mode = "login"

        # left side: logo
        hero = ctk.CTkFrame(self, fg_color=T.HEADER_BG, corner_radius=22)
        hero.pack(side=D.END, fill="both", expand=True, padx=D.pad(28, 14), pady=24)
        inner = ctk.CTkFrame(hero, fg_color="transparent")
        inner.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(inner, text="", image=load_image("logo.png", (640, 360))).pack()
        FaLabel(inner, "Class management and exam platform", size=18, bold=True, color="#D8D8FF",
                anchor="center", justify="center").pack(pady=(14, 0))

        # right side: form
        side = ctk.CTkFrame(self, fg_color="transparent", width=430)
        side.pack(side=D.START, fill="y", padx=D.pad(14, 28), pady=24)
        side.pack_propagate(False)
        card = Card(side, corner_radius=22)
        card.pack(fill="both", expand=True)
        self.card = card
        ctk.CTkLabel(card, text="", image=load_image("wordmark.png", (150, 34))).pack(pady=(26, 0))
        Muted(card, "Welcome to Examin", size=15, anchor="center", justify="center").pack(pady=(4, 14))

        tabs = ctk.CTkFrame(card, fg_color=T.CARD_ALT, corner_radius=12)
        tabs.pack(padx=30, fill="x")
        self.tab_login = ctk.CTkButton(tabs, text=fa("Log in"), height=38, corner_radius=10, font=T.font(15, True),
                                       command=lambda: self.set_mode("login"))
        self.tab_act = ctk.CTkButton(tabs, text=fa("Activate student account"), height=38, corner_radius=10,
                                     font=T.font(14, True), command=lambda: self.set_mode("activate"))
        self.tab_act.pack(side=D.START, expand=True, fill="x", padx=4, pady=4)
        self.tab_login.pack(side=D.START, expand=True, fill="x", padx=4, pady=4)

        self.form = ctk.CTkFrame(card, fg_color="transparent")
        self.form.pack(fill="both", expand=True, padx=30, pady=(10, 14))
        self.set_mode("login")

    # ------------------------------------------------------------------
    def set_mode(self, mode):
        self.mode = mode
        on, off = dict(fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER, text_color="white"), \
            dict(fg_color="transparent", hover_color=T.BORDER, text_color=T.TEXT)
        self.tab_login.configure(**(on if mode == "login" else off))
        self.tab_act.configure(**(on if mode == "activate" else off))
        for w in self.form.winfo_children():
            w.destroy()
        (self._login_form if mode == "login" else self._activate_form)()

    def _lbl(self, text):
        FaLabel(self.form, text, size=14, bold=True, color=T.MUTED).pack(anchor=D.A_START, pady=(10, 4))

    def _error_label(self):
        self.err = FaLabel(self.form, "", size=13, bold=True, color=T.RED, wrap=True)
        self.err.pack(fill="x", pady=(8, 0))

    def _login_form(self):
        self._lbl("Username")
        self.u = LtrEntry(self.form, width=370, on_enter=self.do_login, placeholder_text="Username")
        self.u.pack()
        self._lbl("Password")
        self.p = LtrEntry(self.form, width=370, show="•", on_enter=self.do_login, placeholder_text="Password")
        self.p.pack()
        self._error_label()
        Button(self.form, "Log in to your account", self.do_login, width=370, height=46, size=16).pack(pady=(12, 0))
        if self.db.admin_uses_default_password():
            Muted(self.form, "Admin login: username admin and password admin1234\n(change the password in Settings after logging in)",
                  size=12, wrap=True).pack(fill="x", pady=(14, 0))
        else:
            Muted(self.form, "Are you a student and haven't logged in yet? Create a password in the \"Activate account\" tab.",
                  size=12, wrap=True).pack(fill="x", pady=(14, 0))
        self.u.focus_entry()

    def _activate_form(self):
        Muted(self.form, "Your username must have been registered by the admin or teacher beforehand.", size=13, wrap=True).pack(
            fill="x", pady=(2, 0))
        self._lbl("Username (the one the admin registered)")
        self.u = LtrEntry(self.form, width=370, on_enter=self.do_activate, placeholder_text="ArmanAsheri")
        self.u.pack()
        self._lbl("New password")
        self.p = LtrEntry(self.form, width=370, show="•", on_enter=self.do_activate)
        self.p.pack()
        self._lbl("Repeat password")
        self.p2 = LtrEntry(self.form, width=370, show="•", on_enter=self.do_activate)
        self.p2.pack()
        self._error_label()
        Button(self.form, "Activate account", self.do_activate, width=370, height=46, size=16, kind="blue").pack(pady=(12, 0))
        self.u.focus_entry()

    # ------------------------------------------------------------------
    def do_login(self):
        try:
            user = self.db.login(self.u.get(), self.p.get())
        except ExaminError as e:
            self.err.set(str(e))
            return
        self.app.login_success(user)

    def do_activate(self):
        try:
            self.db.activate_student(self.u.get(), self.p.get(), self.p2.get())
        except ExaminError as e:
            self.err.set(str(e))
            return
        name = self.u.get().strip()
        self.set_mode("login")
        self.u.set(name)
        self.p.focus_set()
        self.app.toast("Your account is activated. You can log in now.")
