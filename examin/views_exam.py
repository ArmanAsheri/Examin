"""Exam-taking page: simple and focused, with a total timer and a per-question timer."""
import math
import time

import customtkinter as ctk

from . import theme as T
from .layout import D
from .views_base import View
from .widgets import Button, Card, Chip, FaLabel, confirm, format_seconds, set_button_text


class OptionRow(ctk.CTkFrame):
    """One answer option (A to D); clicking anywhere on it selects it."""

    def __init__(self, master, letter, text, on_click):
        super().__init__(master, fg_color=T.CARD, border_width=2, border_color=T.BORDER, corner_radius=14)
        self.letter = letter
        try:
            self.configure(cursor="hand2")
        except Exception:
            pass
        self.badge = ctk.CTkLabel(self, text=letter, width=40, height=40, corner_radius=20, fg_color=T.CARD_ALT,
                                  text_color=T.TEXT, font=T.font(17, True))
        self.badge.pack(side=D.START, padx=16, pady=12)
        self.lab = FaLabel(self, text, size=18, wrap=True)
        self.lab.pack(side=D.START, fill="x", expand=True, padx=D.pad(16, 0), pady=12)
        for w in (self, self.badge, self.lab):
            w.bind("<Button-1>", lambda _e: on_click(letter), add="+")

    def set_selected(self, sel):
        self.configure(border_color=T.PURPLE if sel else T.BORDER, fg_color=T.PURPLE_BG if sel else T.CARD)
        self.badge.configure(fg_color=T.PURPLE if sel else T.CARD_ALT, text_color="white" if sel else T.TEXT)


class ExamView(View):
    _job = None
    def build(self):
        aid = self.params["attempt_id"]
        a = self.db.get_attempt(aid)
        self.finished = False
        self._job = None
        if not a or a["student_id"] != self.user["id"] or a["finished_at"]:
            self.after(10, lambda: self.app.navigate("result", replace=True, attempt_id=aid) if a and a["finished_at"]
                       else self.app.navigate("exams", replace=True))
            return
        self.aid = aid
        self.exam = self.db.get_exam(a["exam_id"])
        self.qs = self.db.exam_questions(a["exam_id"])
        self.answers = self.db.attempt_answers(aid)
        self.per_q = self.exam["per_question_seconds"]
        self.allow_back = bool(self.exam["allow_back"]) and not self.per_q
        rem = self.db.remaining_total_seconds(aid)
        self.deadline_total = None if rem is None else time.monotonic() + rem
        self.idx = next((i for i, q in enumerate(self.qs) if self.answers.get(q["id"]) is None), 0)
        self.q_deadline = None
        self._last = {}
        self.app.focus_mode(True)
        self._build_ui()
        self.show_question(self.idx, reset_timer=True)
        self._job = self.after(250, self.tick)

    def destroy(self):
        self.finished = True
        if self._job:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
        super().destroy()

    # ------------------------------------------------------------------ Build the interface
    def _build_ui(self):
        root = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=T.BORDER)
        root.pack(fill="both", expand=True, padx=50, pady=8)

        top = Card(root)
        top.pack(fill="x", pady=(6, 10))
        r1 = ctk.CTkFrame(top, fg_color="transparent")
        r1.pack(fill="x", padx=18, pady=(14, 4))
        t = ctk.CTkFrame(r1, fg_color="transparent")
        t.pack(side=D.START)
        FaLabel(t, self.exam["title"], size=21, bold=True).pack(anchor=D.A_START)
        FaLabel(t, f"Class {self.exam['class_name']}", size=13, color=T.MUTED).pack(anchor=D.A_START)
        timers = ctk.CTkFrame(r1, fg_color="transparent")
        timers.pack(side=D.END)
        self.total_chip = Chip(timers, "", T.TEXT, T.CARD_ALT, size=16)
        self.pq_chip = Chip(timers, "", T.TEXT, T.CARD_ALT, size=16)
        if self.deadline_total is not None:
            self.total_chip.pack(side=D.END, padx=4)
        if self.per_q:
            self.pq_chip.pack(side=D.END, padx=4)
        r2 = ctk.CTkFrame(top, fg_color="transparent")
        r2.pack(fill="x", padx=18, pady=(2, 14))
        self.counter = FaLabel(r2, "", size=15, bold=True, color=T.PURPLE)
        self.counter.pack(side=D.START)
        self.stats = FaLabel(r2, "", size=14, color=T.MUTED)
        self.stats.pack(side=D.END)
        self.bar = ctk.CTkProgressBar(r2, height=10, progress_color=T.PURPLE, fg_color=T.CARD_ALT)
        self.bar.pack(side=D.START, fill="x", expand=True, padx=18)

        qc = Card(root)
        qc.pack(fill="x", pady=6)
        self.qnum = Chip(qc, "", T.PURPLE, T.PURPLE_BG, size=14)
        self.qnum.pack(anchor=D.A_START, padx=18, pady=(16, 6))
        self.qtext = FaLabel(qc, "", size=22, bold=True, wrap=True)
        self.qtext.pack(fill="x", padx=22, pady=(0, 18))

        self.opt_rows = {}
        for L in "ABCD":
            row = OptionRow(root, L, "", self.choose)
            row.pack(fill="x", pady=5)
            self.opt_rows[L] = row

        nav = ctk.CTkFrame(root, fg_color="transparent")
        nav.pack(fill="x", pady=(10, 4))
        self.next_btn = Button(nav, "Next", self.on_next, width=150, height=46, size=16)
        self.prev_btn = Button(nav, "Back", self.on_prev, kind="secondary", width=130, height=46, size=16)
        if D.LTR:  # previous on the left, next on the right
            self.prev_btn.pack(side=D.START)
            self.next_btn.pack(side=D.START, padx=10)
        else:
            self.next_btn.pack(side=D.START)
            self.prev_btn.pack(side=D.START, padx=10)
        Button(nav, "Clear answer", self.clear_answer, kind="ghost", height=46).pack(side=D.START, padx=4)
        Button(nav, "Finish & submit exam", lambda: self.finish(), kind="success", width=190, height=46, size=16).pack(side=D.END)

        pal = Card(root)
        pal.pack(fill="x", pady=(14, 8))
        FaLabel(pal, "Question navigator" + ("" if self.allow_back else "  (view only; going back is not possible in this exam)"),
                size=13, bold=True, color=T.MUTED).pack(anchor=D.A_START, padx=18, pady=(10, 4))
        grid = ctk.CTkFrame(pal, fg_color="transparent")
        grid.pack(fill="x", padx=14, pady=(0, 12))
        self.pal_btns = []
        per_row = 12
        for i in range(len(self.qs)):
            b = ctk.CTkButton(grid, text=str(i + 1), width=42, height=34, corner_radius=8, font=T.font(13, True),
                              border_width=2, command=lambda k=i: self.jump(k))
            b.grid(row=i // per_row, column=D.col(i % per_row, per_row), padx=3, pady=3)
            self.pal_btns.append(b)

    # ------------------------------------------------------------------ Show question
    def show_question(self, i, reset_timer=False):
        self.idx = i
        q = self.qs[i]
        n = len(self.qs)
        self.qnum.configure(text=__import__("examin.fa", fromlist=["fa"]).fa(f"Question {i + 1}"))
        self.qtext.set(q["text"])
        for L in "ABCD":
            self.opt_rows[L].lab.set(q[f"opt_{L.lower()}"])
        self.counter.set(f"Question {i + 1} of {n}")
        last = i == n - 1
        set_button_text(self.next_btn, "Finish & submit" if last else "Next")
        self.prev_btn.configure(state="normal" if (self.allow_back and i > 0) else "disabled")
        if reset_timer and self.per_q:
            self.q_deadline = time.monotonic() + self.per_q
        self.refresh_state()

    def refresh_state(self):
        q = self.qs[self.idx]
        cur = self.answers.get(q["id"])
        for L, row in self.opt_rows.items():
            row.set_selected(cur == L)
        answered = sum(1 for x in self.qs if self.answers.get(x["id"]) is not None)
        n = len(self.qs)
        self.stats.set(f"Answered: {answered}   |   Remaining: {n - answered}")
        self.bar.set(answered / n if n else 0)
        for i, b in enumerate(self.pal_btns):
            done = self.answers.get(self.qs[i]["id"]) is not None
            b.configure(fg_color=T.PURPLE if done else T.CARD_ALT, text_color="white" if done else T.TEXT,
                        hover_color=T.PURPLE_HOVER if done else T.BORDER,
                        border_color=T.BLUE if i == self.idx else (T.PURPLE if done else T.BORDER),
                        state="normal" if self.allow_back else "disabled", text_color_disabled="white" if done else T.TEXT)

    # ------------------------------------------------------------------ Actions
    def choose(self, letter):
        if self.finished:
            return
        q = self.qs[self.idx]
        self.answers[q["id"]] = letter
        self.db.save_answer(self.aid, q["id"], letter)
        self.refresh_state()

    def clear_answer(self):
        q = self.qs[self.idx]
        if self.answers.get(q["id"]) is not None:
            self.answers[q["id"]] = None
            self.db.save_answer(self.aid, q["id"], None)
            self.refresh_state()

    def jump(self, k):
        if self.allow_back and not self.finished:
            self.show_question(k)

    def on_prev(self):
        if self.allow_back and self.idx > 0:
            self.show_question(self.idx - 1)

    def on_next(self):
        if self.idx == len(self.qs) - 1:
            self.finish()
        else:
            self.show_question(self.idx + 1, reset_timer=True)

    # ------------------------------------------------------------------ Timers
    def _set_chip(self, chip, key, text, danger):
        if self._last.get(key) != (text, danger):
            self._last[key] = (text, danger)
            from .fa import fa
            chip.configure(text=fa(text), text_color=T.RED if danger else T.TEXT, fg_color=T.RED_BG if danger else T.CARD_ALT)

    def tick(self):
        if self.finished:
            return
        now = time.monotonic()
        if self.deadline_total is not None:
            rem = math.ceil(self.deadline_total - now)
            self._set_chip(self.total_chip, "t", f"Exam time remaining: {format_seconds(rem)}", rem <= 60)
            if rem <= 0:
                return self.finish(auto="Time is up; your answers were submitted.")
        if self.per_q and self.q_deadline is not None:
            remq = math.ceil(self.q_deadline - now)
            self._set_chip(self.pq_chip, "q", f"Time for this question: {format_seconds(remq)}", remq <= 5)
            if remq <= 0:
                if self.idx == len(self.qs) - 1:
                    return self.finish(auto="Time for the last question ran out; the exam was submitted.")
                self.show_question(self.idx + 1, reset_timer=True)  # an unanswered question stays unanswered (not wrong)
        self._job = self.after(250, self.tick)

    # ------------------------------------------------------------------ Finish
    def finish(self, auto=None):
        if self.finished:
            return
        if not auto:
            left = sum(1 for x in self.qs if self.answers.get(x["id"]) is None)
            msg = (f"You have {left} unanswered question(s) (unanswered questions are not counted as wrong). " if left else "You have answered all the questions. ") + \
                  "After submitting you cannot make changes. Submit the exam?"
            if not confirm(self.app, "Final submit", msg, "Submit exam"):
                return
            if self.finished:
                return
        self.finished = True
        self.db.finish_attempt(self.aid)
        self.app.focus_mode(False)
        if auto:
            self.app.toast(auto, "info")
        self.app.navigate("result", replace=True, attempt_id=self.aid)
