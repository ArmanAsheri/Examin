"""Examin main window: brand header, navigation (back/next), side menu and page display."""
import os
import sys
import traceback

import customtkinter as ctk

from . import theme as T
from .layout import D
from .db import DB
from .fa import fa
from .widgets import (Button, FaLabel, confirm, load_image, notify)

LOG_FILE = os.path.join(T.BASE_DIR, "examin_errors.log")


class App(ctk.CTk):
    def __init__(self, db_path):
        super().__init__()
        T.init_fonts()
        self.db = DB(db_path)
        ctk.set_appearance_mode(self.db.get_setting("theme", "dark"))
        self.title("Examin  —  Quiz • Learn • Grow")
        self.configure(fg_color=T.BG)
        w, h = 1260, 800
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(w, sw - 60), min(h, sh - 90)
        self.geometry(f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 3, 0)}")
        self.minsize(1040, 660)
        self._set_icon()

        self.user = None
        self.history, self.hidx = [], -1
        self.exam_active = False
        self.last_class_id = None
        self.registry = {}
        self._build_header()
        self.body = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.body.pack(fill="both", expand=True)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.report_callback_exception = self._on_tk_error
        self.show_login()

    # ------------------------------------------------------------------ Rebuild
    def rebuild(self):
        """Rebuilds everything; the logged-in user and current page are kept."""
        if self.exam_active:
            return
        user, hist, idx = self.user, list(self.history), self.hidx
        for w in self.winfo_children():
            w.destroy()
        self._build_header()
        self.body = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.body.pack(fill="both", expand=True)
        if user is None:
            self.show_login()
            return
        self.user = user
        self._show_user_chip()
        self._build_shell()
        self.history, self.hidx = hist, idx
        self._show(self.history[self.hidx])

    # ------------------------------------------------------------------ Look and feel
    def _set_icon(self):
        try:
            ico = os.path.join(T.ASSETS, "icon.ico")
            if sys.platform == "win32":
                self.after(250, lambda: self.iconbitmap(ico))
            else:
                from PIL import ImageTk, Image
                self._icon_img = ImageTk.PhotoImage(Image.open(os.path.join(T.ASSETS, "icon.png")))
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def _build_header(self):
        """The header is visible on every page: the logo and the Examin wordmark are always in view."""
        head = ctk.CTkFrame(self, fg_color=T.HEADER_BG, corner_radius=0, height=64)
        head.pack(fill="x")
        head.pack_propagate(False)
        ctk.CTkFrame(self, fg_color=T.HEADER_LINE, corner_radius=0, height=3).pack(fill="x")
        self.header = head
        brand = ctk.CTkFrame(head, fg_color="transparent")
        brand.pack(side=D.START, padx=18)
        ctk.CTkLabel(brand, text="", image=load_image("icon_tile.png", (54, 36))).pack(side=D.START)
        ctk.CTkLabel(brand, text="", image=load_image("wordmark.png", (132, 30))).pack(side=D.START, padx=D.pad(0, 12))
        ctk.CTkLabel(head, text="Quiz  •  Learn  •  Grow", font=T.font(14), text_color="#9A9AD0").place(
            relx=0.5, rely=0.5, anchor="center")
        tools = ctk.CTkFrame(head, fg_color="transparent")
        tools.pack(side=D.END, padx=16)
        self.theme_btn = ctk.CTkButton(tools, text="", width=96, height=34, corner_radius=17, font=T.font(13, True),
                                       fg_color="#1B1B45", hover_color="#2A2A66", text_color="white",
                                       command=self.toggle_theme)
        self.theme_btn.pack(side=D.END)
        self.logout_btn = ctk.CTkButton(tools, text=fa("Log out"), width=76, height=34, corner_radius=17,
                                        font=T.font(13, True), fg_color="#3B1D55", hover_color="#5B2A80",
                                        text_color="white", command=self.logout)
        self.user_chip = ctk.CTkLabel(tools, text="", font=T.font(13, True), text_color="#CFCFFF",
                                      fg_color="#1B1B45", corner_radius=17, padx=14, height=34)
        self._refresh_theme_btn()

    def _refresh_theme_btn(self):
        dark = ctk.get_appearance_mode() == "Dark"
        self.theme_btn.configure(text=fa("Light theme") if dark else fa("Dark theme"))

    def toggle_theme(self):
        new = "light" if ctk.get_appearance_mode() == "Dark" else "dark"
        ctk.set_appearance_mode(new)
        self.db.set_setting("theme", new)
        self._refresh_theme_btn()
        self.after(50, self._rerender_current)

    def _rerender_current(self):
        if self.user and self.hidx >= 0 and not self.exam_active:
            self._show(self.history[self.hidx])

    def toast(self, text, kind="success"):
        fg, bg = {"success": (T.GREEN, T.GREEN_BG), "error": (T.RED, T.RED_BG),
                  "info": (T.BLUE, T.BLUE_BG), "warn": (T.YELLOW, T.YELLOW_BG)}[kind]
        lab = ctk.CTkLabel(self, text=fa(text), fg_color=bg, text_color=fg, corner_radius=12,
                           font=T.font(15, True), padx=22, pady=11)
        lab.place(relx=0.5, rely=0.94, anchor="center")
        lab.lift()
        self.after(2800, lab.destroy)

    def _on_tk_error(self, exc, val, tb):
        self._log("".join(traceback.format_exception(exc, val, tb)))
        try:
            self.toast("An unexpected error occurred. Details were saved to examin_errors.log.", "error")
        except Exception:
            pass

    @staticmethod
    def _log(text):
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(text + "\n" + "-" * 60 + "\n")
        except OSError:
            pass

    # ------------------------------------------------------------------ Login / logout
    def _clear_body(self):
        for w in self.body.winfo_children():
            w.destroy()

    def show_login(self):
        from .views_auth import LoginScreen
        self.user = None
        self.exam_active = False
        self.history, self.hidx = [], -1
        for w in (self.logout_btn, self.user_chip):
            w.pack_forget()
        self._clear_body()
        LoginScreen(self, self.body).pack(fill="both", expand=True)

    def login_success(self, user):
        self.user = user
        self.history, self.hidx = [], -1
        self.last_class_id = None
        self._show_user_chip()
        self._build_shell()
        self.navigate("dashboard" if user["role"] == "admin" else "home")

    def _show_user_chip(self):
        role = "Admin" if self.user["role"] == "admin" else "Student"
        self.logout_btn.configure(text=fa("Log out"))
        self.logout_btn.pack(side=D.END, padx=D.pad(8, 0))
        self.user_chip.configure(text=fa(f"{self.user['name']}  ({role})"))
        self.user_chip.pack(side=D.END, padx=D.pad(8, 0))

    def logout(self):
        if self.exam_active and not confirm(self, "Leave exam",
                                            "The exam isn't finished. If you leave, your answers are kept and you can continue later (as long as the total exam time hasn't run out). Leave now?",
                                            "Log out", danger=True):
            return
        self.show_login()

    def _on_close(self):
        if self.exam_active and not confirm(self, "Close app",
                                            "An exam is in progress. Saved answers are kept. Close the app?",
                                            "Close", danger=True):
            return
        self.destroy()

    # ------------------------------------------------------------------ Main frame
    def _build_shell(self):
        from .views_admin import ADMIN_VIEWS
        from .views_student import STUDENT_VIEWS
        self.registry = ADMIN_VIEWS if self.user["role"] == "admin" else STUDENT_VIEWS
        self._clear_body()
        self.sidebar = ctk.CTkFrame(self.body, fg_color=T.SIDEBAR, corner_radius=0, width=232,
                                    border_width=0)
        self.sidebar.pack(side=D.START, fill="y")
        self.sidebar.pack_propagate(False)
        FaLabel(self.sidebar, "Main menu", size=13, bold=True, color=T.MUTED).pack(anchor=D.A_START, padx=20, pady=(16, 6))
        self.nav_buttons = {}
        for key, spec in self.registry.items():
            if not spec["menu"]:
                continue
            b = ctk.CTkButton(self.sidebar, text=fa(spec["label"]), anchor=D.A_START, height=44, corner_radius=10,
                              font=T.font(15, True), fg_color="transparent", text_color=T.TEXT,
                              hover_color=T.CARD_ALT, command=lambda k=key: self.navigate(k))
            b.pack(fill="x", padx=12, pady=2)
            self.nav_buttons[key] = b
        ctk.CTkFrame(self.body, fg_color=T.BORDER, width=1, corner_radius=0).pack(side=D.START, fill="y")
        self.main = ctk.CTkFrame(self.body, fg_color="transparent")
        self.main.pack(side=D.END, fill="both", expand=True)
        self.navbar = ctk.CTkFrame(self.main, fg_color="transparent", height=46)
        self.navbar.pack(fill="x", padx=20, pady=(8, 0))
        back_txt, fwd_txt = ((fa("Back") + "  ›", "‹  " + fa("Next")) if not D.LTR
                             else ("‹  " + fa("Back"), fa("Next") + "  ›"))
        self.back_btn = ctk.CTkButton(self.navbar, text=back_txt, width=104, height=34, corner_radius=10,
                                      font=T.font(14, True), fg_color="transparent", border_width=1,
                                      border_color=T.BORDER, text_color=T.TEXT, hover_color=T.CARD_ALT,
                                      text_color_disabled=T.MUTED, command=self.back)
        self.fwd_btn = ctk.CTkButton(self.navbar, text=fwd_txt, width=104, height=34, corner_radius=10,
                                     font=T.font(14, True), fg_color="transparent", border_width=1,
                                     border_color=T.BORDER, text_color=T.TEXT, hover_color=T.CARD_ALT,
                                     text_color_disabled=T.MUTED, command=self.forward)
        self.back_btn.pack(side=D.START)
        self.fwd_btn.pack(side=D.START, padx=8)
        self.home_btn = Button(self.navbar, "Home", lambda: self.navigate(
            "dashboard" if self.user["role"] == "admin" else "home"), kind="ghost", height=34, size=14, width=110)
        self.home_btn.pack(side=D.START, padx=8)
        self.content = ctk.CTkFrame(self.main, fg_color="transparent")
        self.content.pack(fill="both", expand=True)

    def focus_mode(self, on):
        """During an exam the menu and navigation buttons are hidden to keep the screen simple and focused."""
        self.exam_active = on
        if on:
            self.navbar.pack_forget()
            self.sidebar.pack_forget()
        else:
            self.content.pack_forget()
            self.sidebar.pack(side=D.START, fill="y", before=self.main)
            self.navbar.pack(fill="x", padx=20, pady=(8, 0))
            self.content.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ Navigation
    def navigate(self, name, replace=False, **params):
        if self.exam_active:
            return
        entry = (name, params)
        if replace and self.hidx >= 0:
            self.history[self.hidx] = entry
        else:
            del self.history[self.hidx + 1:]
            self.history.append(entry)
            self.hidx = len(self.history) - 1
        self._show(entry)

    def back(self):
        if self.hidx > 0 and not self.exam_active:
            self.hidx -= 1
            self._show(self.history[self.hidx])

    def forward(self):
        if self.hidx < len(self.history) - 1 and not self.exam_active:
            self.hidx += 1
            self._show(self.history[self.hidx])

    def _update_nav_state(self):
        self.back_btn.configure(state="normal" if self.hidx > 0 else "disabled")
        self.fwd_btn.configure(state="normal" if self.hidx < len(self.history) - 1 else "disabled")

    def _show(self, entry):
        name, params = entry
        spec = self.registry.get(name)
        if spec is None:
            name, spec, params = "dashboard" if self.user["role"] == "admin" else "home", None, {}
            spec = self.registry[name]
        for key, b in self.nav_buttons.items():
            active = key == spec.get("section", name)
            b.configure(fg_color=T.PURPLE if active else "transparent",
                        text_color="white" if active else T.TEXT,
                        hover_color=T.PURPLE_HOVER if active else T.CARD_ALT)
        for w in self.content.winfo_children():
            w.destroy()
        try:
            view = spec["view"](self, self.content, **params)
            view.pack(fill="both", expand=True)
        except Exception:
            self._log(traceback.format_exc())
            self._error_page()
        if not self.exam_active:
            self._update_nav_state()

    def _error_page(self):
        for w in self.content.winfo_children():
            w.destroy()
        box = ctk.CTkFrame(self.content, fg_color=T.CARD, corner_radius=14, border_width=1, border_color=T.BORDER)
        box.pack(padx=60, pady=60, fill="x")
        FaLabel(box, "Sorry, this page could not be displayed", size=20, bold=True, color=T.RED).pack(pady=(24, 6), padx=20)
        FaLabel(box, "Error details were saved to examin_errors.log next to the program. You can go back to the home page.",
                size=14, color=T.MUTED, wrap=True).pack(fill="x", padx=20)
        Button(box, "Back to home", lambda: self.navigate(
            "dashboard" if self.user["role"] == "admin" else "home", replace=True)).pack(pady=20)

    def refresh(self):
        """Rebuilds the current page (after data changes)."""
        if self.hidx >= 0:
            self._show(self.history[self.hidx])
