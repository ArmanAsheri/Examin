"""Admin panel: exams, exam builder, results, ranking, objections, points and rewards."""
import csv
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from . import dates
from . import theme as T
from .layout import D
from .db import ExaminError
from .fa import shorten
from .views_base import View, class_items, timing_lines
from .widgets import (Banner, Button, Card, Check, Chip, DataTable, DateTimeField, Dialog, FaEntry, FaLabel,
                      FaOptionMenu, Field, LtrEntry, Muted, StatCard, Switch, confirm, fmt_score)


def _empty_classes(view, body):
    card = view.section(body, "Create a class first")
    Button(card, "Go to class management", lambda: view.go("classes")).pack(padx=18, pady=(0, 16), anchor=D.A_START)


def _pct(x):
    return f"{round(x * 100)}%"


# ============================================================================== Exam list
class AdminExams(View):
    def build(self):
        body = self.page("Manage exams", "Exams are built from the active questions in that class's question bank.",
                         actions=[lambda p: Button(p, "New exam", lambda: self.go("exam_edit"), kind="blue")])
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x", padx=10)
        self.menu = FaOptionMenu(top, class_items(self.db, with_all=True), command=self.fill, width=260)
        Field(top, "Show exams of class", lambda p: self.menu).pack(side=D.START)
        card = self.section(body, "Exams")
        self.table = DataTable(card, [("Title", 4), ("Class", 3), ("Questions", 1), ("Timing", 7), ("Participants", 2),
                                      ("Average", 2), ("Actions", 5)],
                               empty_text="No exams have been created yet. Start with the \"New exam\" button.")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        self.fill()

    def fill(self, _=None):
        rows = []
        for e in self.db.list_exams(self.menu.value()):
            eid = e["id"]
            rows.append([shorten(e["title"], 30), e["class_name"], e["question_count"], "\n".join(timing_lines(e)),
                         e["participants"], ("score", e["avg_score"]),
                         ("buttons", [("Results", lambda i=eid: self.go("results", exam_id=i), "secondary"),
                                      ("Edit", lambda i=eid: self.go("exam_edit", exam_id=i), "secondary"),
                                      ("Delete", lambda i=eid: self.delete(i), "danger")])])
        self.table.set_rows(rows)

    def delete(self, eid):
        e = self.db.get_exam(eid)
        n = len(self.db.exam_participants(eid))
        extra = f" The results of {n} participant(s) will also be deleted." if n else ""
        if confirm(self.app, "Delete exam", f"Delete exam \"{e['title']}\"?{extra}", "Delete", danger=True):
            self.db.delete_exam(eid)
            self.fill()
            self.toast("Exam deleted.")


# ============================================================================== Create / edit exam
class AdminExamEditor(View):
    def build(self):
        self.eid = self.params.get("exam_id")
        self.exam = self.db.get_exam(self.eid) if self.eid else None
        body = self.page("Edit exam" if self.exam else "Create new exam")
        classes = class_items(self.db)
        if not classes:
            return _empty_classes(self, body)
        if self.exam and self.db.exam_has_attempts(self.eid):
            Banner(body, "This exam has participants and can no longer be edited (so that recorded results are not disturbed). If a change is needed, create a new exam.", "warn").pack(fill="x", padx=10, pady=8)
            Button(body, "View results", lambda: self.go("results", exam_id=self.eid), kind="blue").pack(anchor=D.A_START, padx=10)
            return

        e = self.exam
        card = self.section(body, "Exam information")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.title_in = FaEntry(row, width=420)
        if e:
            self.title_in.set(e["title"])
        Field(row, "Exam title", lambda p: self.title_in).pack(side=D.START)
        self.class_menu = FaOptionMenu(row, classes, command=self.load_questions, width=260)
        start_cid = e["class_id"] if e else (self.params.get("class_id") or self.app.last_class_id or classes[0][1])
        self.class_menu.select(start_cid)
        if e:
            self.class_menu.configure(state="disabled")
        Field(row, "Class", lambda p: self.class_menu).pack(side=D.START, padx=16)

        self.qcard = self.section(body, "Exam questions")
        self.qbar = ctk.CTkFrame(self.qcard, fg_color="transparent")
        self.qbar.pack(fill="x", padx=18)
        self.count = FaLabel(self.qbar, "", size=14, bold=True, color=T.PURPLE)
        self.count.pack(side=D.START)
        Button(self.qbar, "Clear selection", lambda: self.select_all(False), kind="secondary", height=32, size=13).pack(side=D.END, padx=4)
        Button(self.qbar, "Select all", lambda: self.select_all(True), kind="secondary", height=32, size=13).pack(side=D.END, padx=4)
        self.qlist = ctk.CTkScrollableFrame(self.qcard, fg_color=T.CARD_ALT, height=250, corner_radius=10)
        self.qlist.pack(fill="x", padx=18, pady=(8, 6))
        Muted(self.qcard, "Only active questions are shown. Select as many as you like; the score is always calculated out of 20.",
              size=12, wrap=True).pack(fill="x", padx=18, pady=(0, 12))

        t = self.section(body, "Timing",
                         "These three features are independent; turn each one on or off as you like.")
        # 1) Access window
        c1 = Card(t, fg_color=T.CARD_ALT)
        c1.pack(fill="x", padx=18, pady=6)
        FaLabel(c1, "1) Access window (when students can start the exam)", size=15, bold=True).pack(anchor=D.A_START, padx=14, pady=(10, 4))
        self.start = DateTimeField(c1, "Start time limit", enabled=bool(e and e["start_at"]))
        self.start.pack(fill="x", padx=14, pady=4)
        self.end = DateTimeField(c1, "End time limit", enabled=bool(e and e["end_at"]))
        self.end.pack(fill="x", padx=14, pady=(4, 12))
        if e:
            self.start.set(e["start_at"])
            self.end.set(e["end_at"])
        # 2) Total time
        c2 = Card(t, fg_color=T.CARD_ALT)
        c2.pack(fill="x", padx=18, pady=6)
        FaLabel(c2, "2) Total exam time (the exam is submitted automatically when time runs out)", size=15, bold=True).pack(anchor=D.A_START, padx=14, pady=(10, 4))
        r2 = ctk.CTkFrame(c2, fg_color="transparent")
        r2.pack(fill="x", padx=14, pady=(0, 12))
        self.total_on = tk.BooleanVar(value=bool(e and e["total_seconds"]))
        Switch(r2, "Active", self.total_on, self.refresh_state).pack(side=D.START)
        self.total_min = LtrEntry(r2, width=90)
        self.total_min.pack(side=D.START, padx=D.pad(14, 6))
        FaLabel(r2, "minutes", size=14, color=T.MUTED).pack(side=D.START)
        if e and e["total_seconds"]:
            self.total_min.set(str(e["total_seconds"] // 60))
        # 3) Time per question
        c3 = Card(t, fg_color=T.CARD_ALT)
        c3.pack(fill="x", padx=18, pady=(6, 14))
        FaLabel(c3, "3) Per-question timer (moves to the next question automatically when time runs out; an unanswered question is not counted as wrong)",
                size=15, bold=True).pack(anchor=D.A_START, padx=14, pady=(10, 4))
        r3 = ctk.CTkFrame(c3, fg_color="transparent")
        r3.pack(fill="x", padx=14, pady=(0, 6))
        self.pq_on = tk.BooleanVar(value=bool(e and e["per_question_seconds"]))
        Switch(r3, "On (off by default)", self.pq_on, self.refresh_state).pack(side=D.START)
        self.pq_sec = LtrEntry(r3, width=90)
        self.pq_sec.pack(side=D.START, padx=D.pad(14, 6))
        FaLabel(r3, "seconds per question", size=14, color=T.MUTED).pack(side=D.START)
        if e and e["per_question_seconds"]:
            self.pq_sec.set(str(e["per_question_seconds"]))
        r4 = ctk.CTkFrame(c3, fg_color="transparent")
        r4.pack(fill="x", padx=14, pady=(0, 12))
        self.back_var = tk.BooleanVar(value=bool(e["allow_back"]) if e else True)
        self.back_chk = Check(r4, "Allow students to go back to the previous question (disabled with the per-question timer)", self.back_var)
        self.back_chk.pack(side=D.START)

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=(4, 18))
        Button(bar, "Save exam" if e else "Create exam", self.save, kind="success", width=190, height=46, size=16).pack(side=D.START)
        Button(bar, "Cancel", lambda: self.app.back(), kind="secondary", width=120, height=46).pack(side=D.START, padx=12)
        self.vars = {}
        self.preselect = set()
        if e:
            self.preselect = {r["source_id"] for r in self.db.exam_questions(self.eid)}
        self.load_questions(self.class_menu.value())
        self.refresh_state()

    def refresh_state(self):
        self.total_min.configure(state="normal" if self.total_on.get() else "disabled")
        self.pq_sec.configure(state="normal" if self.pq_on.get() else "disabled")
        if self.pq_on.get():
            self.back_var.set(False)
            self.back_chk.configure(state="disabled")
        else:
            self.back_chk.configure(state="normal")

    def load_questions(self, cid):
        for w in self.qlist.winfo_children():
            w.destroy()
        self.vars = {}
        qs = self.db.list_questions(cid, only_active=True)
        if not qs:
            FaLabel(self.qlist, "This class has no active questions. Add questions first in the \"Question bank\" section.", size=14,
                    color=T.MUTED, anchor="center", justify="center").pack(pady=30, fill="x")
        for i, q in enumerate(qs, 1):
            var = tk.BooleanVar(value=q["id"] in self.preselect)
            self.vars[q["id"]] = var
            row = ctk.CTkFrame(self.qlist, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkCheckBox(row, text="", variable=var, width=26, checkbox_width=22, checkbox_height=22,
                            fg_color=T.PURPLE, hover_color=T.PURPLE_HOVER, border_color=T.BORDER,
                            command=self.update_count).pack(side=D.START, padx=D.pad(6, 4))
            lab = FaLabel(row, f"{i}.  {shorten(q['text'], 90)}", size=14)
            lab.pack(side=D.START, fill="x", expand=True)
            lab.bind("<Button-1>", lambda _e, v=var: (v.set(not v.get()), self.update_count()))
        self.update_count()

    def select_all(self, on):
        for v in self.vars.values():
            v.set(on)
        self.update_count()

    def update_count(self):
        n = sum(1 for v in self.vars.values() if v.get())
        self.count.set(f"{n} question(s) selected of {len(self.vars)}")

    @staticmethod
    def _int(entry, what):
        try:
            v = int(entry.get().strip())
        except ValueError:
            raise ExaminError(f"Enter {what} as a whole number.")
        if v <= 0:
            raise ExaminError(f"{what} must be greater than zero.")
        return v

    def save(self):
        try:
            qids = [q for q, v in self.vars.items() if v.get()]
            total = self._int(self.total_min, "Total time (minutes)") * 60 if self.total_on.get() else None
            pq = self._int(self.pq_sec, "Time per question (seconds)") if self.pq_on.get() else None
            args = dict(start_at=self.start.get(), end_at=self.end.get(), total_seconds=total,
                        per_question_seconds=pq, allow_back=self.back_var.get())
            if self.exam:
                self.db.update_exam(self.eid, self.title_in.get(), qids, **args)
            else:
                cid = self.class_menu.value()
                self.app.last_class_id = cid
                self.db.create_exam(cid, self.title_in.get(), qids, **args)
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.toast("Exam saved.")
        self.app.navigate("exams")


# ============================================================================== Results
class AdminResults(View):
    def build(self):
        body = self.page("Exam results")
        exams = self.db.list_exams()
        if not exams:
            card = self.section(body, "No exams have been created yet")
            Button(card, "Create exam", lambda: self.go("exam_edit"), kind="blue").pack(anchor=D.A_START, padx=18, pady=(0, 16))
            return
        items = [(f"{e['class_name']}  —  {e['title']}", e["id"]) for e in exams]
        self.eid = self.params.get("exam_id") or items[0][1]
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x", padx=10)
        self.menu = FaOptionMenu(top, items, command=lambda v: self.app.navigate("results", replace=True, exam_id=v), width=460)
        self.menu.select(self.eid)
        Field(top, "Exam", lambda p: self.menu).pack(side=D.START)
        Button(top, "Save results (Excel / CSV)", self.export, kind="secondary").pack(side=D.END, pady=(22, 0))

        st = self.db.exam_stats(self.eid)
        ex = self.db.get_exam(self.eid)
        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="x", padx=4, pady=6)
        cards = [("Participants", f"{st['participants']} of {st['members']}", T.PURPLE),
                 ("Exam avg. (of 20)", fmt_score(st["avg"]), T.grade_colors(st["avg"])[0] if st["avg"] is not None else T.MUTED),
                 ("Highest score", fmt_score(st["max"]), T.GREEN), ("Lowest score", fmt_score(st["min"]), T.RED),
                 ("Objections", st["objections"], T.YELLOW if st["objection_ratio"] <= 0.5 else T.RED)]
        for i, c in enumerate(cards):
            grid.grid_columnconfigure(D.col(i, 5), weight=1, uniform="r")
            StatCard(grid, *c).grid(row=0, column=D.col(i, 5), sticky="nsew", padx=6)
        if st["objection_ratio"] > 0.5:
            Banner(body, f"Warning: {_pct(st['objection_ratio'])} of this exam's participants objected.", "warn").pack(fill="x", padx=10, pady=6)

        card = self.section(body, f"Results of \"{ex['title']}\"", f"Class {ex['class_name']}  •  {ex['question_count']} questions")
        self.rows = self.db.exam_participants(self.eid)
        t = DataTable(card, [("#", 1), ("Student name", 4), ("Username", 3), ("Score (out of 20)", 2), ("Correct of total", 2),
                             ("Wrong", 1), ("Unanswered", 1), ("Submitted at", 3)],
                      empty_text="Nobody has taken this exam yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[i, r["full_name"], r["username"], ("score", r["score20"]), f"{r['correct']} of {r['total']}",
                     r["wrong"], r["unanswered"], dates.fmt_datetime(r["finished_at"])]
                    for i, r in enumerate(self.rows, 1)])

        done = {r["student_id"] for r in self.rows}
        missing = [m for m in self.db.class_members(ex["class_id"]) if m["id"] not in done]
        if missing:
            card = self.section(body, f"Did not participate ({len(missing)})")
            FaLabel(card, ", ".join(m["full_name"] for m in missing), size=14, color=T.MUTED, wrap=True).pack(
                fill="x", padx=18, pady=(0, 14))

    def export(self):
        ex = self.db.get_exam(self.eid)
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=f"results-{ex['title']}.csv",
                                            filetypes=[("CSV (opens in Excel)", "*.csv")])
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["Name", "Username", "Score out of 20", "Correct answer", "Wrong answers", "Unanswered", "Total questions", "Submitted at"])
            for r in self.rows:
                w.writerow([r["full_name"], r["username"], r["score20"], r["correct"], r["wrong"], r["unanswered"],
                            r["total"], dates.fmt_datetime(r["finished_at"])])
        self.toast("Results file saved.")


# ============================================================================== Ranking
class AdminRanking(View):
    def build(self):
        body = self.page("Student rankings", "Rank is based on the average score (out of 20) of each student's exams in that class.")
        classes = class_items(self.db)
        if not classes:
            return _empty_classes(self, body)
        cid = self.params.get("class_id") or (self.app.last_class_id if self.app.last_class_id in [v for _, v in classes] else classes[0][1])
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x", padx=10)
        self.menu = FaOptionMenu(top, classes, command=lambda v: self.app.navigate("ranking", replace=True, class_id=v), width=300)
        self.menu.select(cid)
        self.app.last_class_id = cid
        Field(top, "Class", lambda p: self.menu).pack(side=D.START)
        legend = ctk.CTkFrame(top, fg_color="transparent")
        legend.pack(side=D.END, pady=(22, 0))
        Chip(legend, "Red: 8 and below", T.RED, T.RED_BG).pack(side=D.END, padx=3)
        Chip(legend, "Yellow: above 8 up to 14", T.YELLOW, T.YELLOW_BG).pack(side=D.END, padx=3)
        Chip(legend, "Green: above 14", T.GREEN, T.GREEN_BG).pack(side=D.END, padx=3)

        ranked, unranked = self.db.class_ranking(cid)
        card = self.section(body, "Ranking table")
        t = DataTable(card, [("Rank", 1), ("Student name", 4), ("Username", 3), ("Exams", 1), ("Average (out of 20)", 2),
                             ("Exam Points", 2), ("Bonus grade (reward)", 2)],
                      empty_text="No student has taken any exam in this class yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[("chip", str(r["rank"]), T.PURPLE, T.PURPLE_BG), r["full_name"], r["username"], r["exam_count"],
                     ("score", r["avg_score"]), r["points"], f"+{fmt_score(r['bonus'])}" if r["bonus"] else "—"]
                    for r in ranked])
        if unranked:
            card = self.section(body, f"Haven't taken any exam yet ({len(unranked)})",
                                "These students are not ranked with a score of zero.")
            FaLabel(card, ", ".join(r["full_name"] for r in unranked), size=14, color=T.MUTED, wrap=True).pack(
                fill="x", padx=18, pady=(0, 14))


# ============================================================================== Objections
class AdminObjections(View):
    def build(self):
        body = self.page("Objections", "Students object with a single click, without writing any text. If more than 50% of an exam's participants object, a warning is shown.")
        unseen = {o["id"] for o in self.db.list_objections() if not o["seen"]}
        summary = self.db.objection_summary()
        card = self.section(body, "Summary by exam")
        t = DataTable(card, [("Exam", 4), ("Class", 3), ("Participants", 2), ("Objection", 2), ("Percent", 2), ("Status", 3), ("", 2)],
                      empty_text="No objections have been registered yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        rows = []
        for s in summary:
            warn = ("chip", "Warning: over 50%", T.RED, T.RED_BG) if s["warn"] else ("chip", "Normal", T.GREEN, T.GREEN_BG)
            rows.append([shorten(s["exam"]["title"], 30), s["exam"]["class_name"], s["participants"], s["objections"],
                         _pct(s["objection_ratio"]), warn,
                         ("buttons", [("Results", lambda i=s["exam"]["id"]: self.go("results", exam_id=i), "secondary")])])
        t.set_rows(rows)

        card = self.section(body, "Who objected")
        t = DataTable(card, [("Student", 4), ("Username", 3), ("Exam", 4), ("Class", 3), ("Date", 3), ("", 1)],
                      empty_text="No objections have been registered yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[o["full_name"], o["username"], shorten(o["title"], 30), o["class_name"],
                     dates.fmt_datetime(o["created_at"]),
                     ("chip", "New", T.BLUE, T.BLUE_BG) if o["id"] in unseen else ""]
                    for o in self.db.list_objections()])
        self.db.mark_objections_seen()


# ============================================================================== Points and rewards
class AdminPoints(View):
    def build(self):
        body = self.page("Manage points & rewards", "Exam Points are summed across the whole app and are not limited to one class.")
        card = self.section(body, "How points are calculated")
        for line in ("10 points are given for each correct answer.",
                     "If every question in an exam is answered correctly, the base points are doubled (e.g. 10 of 10 = 200 and 15 of 15 = 300).",
                     "Wrong and unanswered questions earn no points, and there are no negative points."):
            FaLabel(card, "•  " + line, size=14, color=T.MUTED, wrap=True).pack(fill="x", padx=18, pady=2)
        ctk.CTkFrame(card, fg_color="transparent", height=10).pack()

        # --- Rewards
        card = self.section(body, "Bonus-grade rewards",
                            "When a student's total Exam Points reach a threshold, that threshold's \"bonus grade\" is shown next to their average. If several thresholds are reached, the highest active one applies.")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 8))
        self.thr = LtrEntry(row, width=150, on_enter=self.add_reward)
        self.bon = LtrEntry(row, width=150, on_enter=self.add_reward)
        Field(row, "Points threshold", lambda p: self.thr).pack(side=D.START)
        Field(row, "Bonus grade", lambda p: self.bon).pack(side=D.START, padx=12)
        Button(row, "Add reward", self.add_reward, width=140).pack(side=D.START, pady=(22, 0))
        self.rtable = DataTable(card, [("Points threshold", 2), ("Bonus grade", 2), ("Status", 2), ("Actions", 5)],
                                empty_text="No rewards have been defined yet.")
        self.rtable.pack(fill="x", padx=14, pady=(4, 14))

        # --- First-finisher bonus
        card = self.section(body, "First-finisher bonus",
                            "Only the first student who completes the exam with all answers correct gets this bonus (in Exam Points). If the fastest student has even one wrong or unanswered question, the bonus goes to the next qualifying student.")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.fb_on = tk.BooleanVar(value=self.db.get_setting("first_bonus_enabled") == "1")
        Switch(row, "Active", self.fb_on).pack(side=D.START)
        self.fb_pts = LtrEntry(row, width=110)
        self.fb_pts.set(self.db.get_setting("first_bonus_points", "50"))
        self.fb_pts.pack(side=D.START, padx=D.pad(18, 6))
        FaLabel(row, "Bonus points", size=14, color=T.MUTED).pack(side=D.START)
        Button(row, "Save", self.save_bonus, width=100).pack(side=D.START, padx=14)

        # --- Points table
        card = self.section(body, "Students' Exam Points table")
        t = DataTable(card, [("Rank", 1), ("Student name", 4), ("Username", 3), ("Exams", 1), ("Exam Points", 2), ("Current bonus grade", 2)],
                      empty_text="Nobody has earned any points yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[("chip", str(r["rank"]), T.PURPLE, T.PURPLE_BG), r["full_name"], r["username"], r["exam_count"], r["points"],
                     f"+{fmt_score(r['bonus'])}" if r["bonus"] else "—"] for r in self.db.points_leaderboard()])
        self.fill_rewards()

    def fill_rewards(self):
        rows = []
        for r in self.db.list_rewards():
            st = ("chip", "Active", T.GREEN, T.GREEN_BG) if r["active"] else ("chip", "Disabled", T.MUTED, T.CARD_ALT)
            rows.append([r["threshold"], f"+{fmt_score(r['bonus_grade'])}", st,
                         ("buttons", [("Edit", lambda i=r["id"]: self.edit_reward(i), "secondary"),
                                      ("Disabled" if r["active"] else "Active", lambda i=r["id"]: self.toggle(i), "secondary"),
                                      ("Delete", lambda i=r["id"]: self.delete(i), "danger")])])
        self.rtable.set_rows(rows)

    def add_reward(self):
        try:
            self.db.add_reward(self.thr.get(), self.bon.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.thr.clear(); self.bon.clear()
        self.fill_rewards()
        self.toast("Reward added.")

    def edit_reward(self, rid):
        r = next(x for x in self.db.list_rewards() if x["id"] == rid)
        d = Dialog(self.app, "Edit reward", 480, 300)
        thr, bon = LtrEntry(d.body, width=200), LtrEntry(d.body, width=200)
        thr.set(str(r["threshold"])); bon.set(fmt_score(r["bonus_grade"]))
        Field(d.body, "Points threshold", lambda p: thr).pack(anchor=D.A_START)
        Field(d.body, "Bonus grade", lambda p: bon).pack(anchor=D.A_START, pady=(8, 0))

        def save():
            try:
                self.db.update_reward(rid, thr.get(), bon.get())
            except ExaminError as e:
                return self.toast(str(e), "error")
            d.destroy(); self.reload()

        Button(d.body, "Save", save, width=120).pack(side="bottom", anchor=D.A_START)

    def toggle(self, rid):
        self.db.toggle_reward(rid); self.reload()

    def delete(self, rid):
        if confirm(self.app, "Delete reward", "Delete this reward?", "Delete", danger=True):
            self.db.delete_reward(rid); self.reload()

    def save_bonus(self):
        try:
            self.db.set_first_bonus(self.fb_on.get(), self.fb_pts.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.toast("Bonus settings saved.")
