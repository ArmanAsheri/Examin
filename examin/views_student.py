"""Student panel: home, classes, exams, history, points, account, exam result."""
import customtkinter as ctk

from . import dates
from . import theme as T
from .layout import D
from .db import ExaminError
from .fa import shorten
from .views_admin import AboutView, _stat_grid
from .views_base import View, class_items, timing_lines
from .widgets import (Banner, Button, Card, Chip, DataTable, Dialog, FaLabel, FaOptionMenu, Field, LtrEntry,
                      Muted, StatCard, confirm, fmt_score)

STATUS_CHIP = {
    "available": ("Available", T.GREEN, T.GREEN_BG),
    "in_progress": ("In progress", T.BLUE, T.BLUE_BG),
    "upcoming": ("Not started yet", T.YELLOW, T.YELLOW_BG),
    "closed": ("Access time ended", T.RED, T.RED_BG),
    "done": ("Completed", T.PURPLE, T.PURPLE_BG),
}


def _start_exam_flow(view, e):
    """Shows the exam rules first, then starts the exam."""
    if e["status"] == "in_progress":
        proceed = True
    else:
        lines = [f"Number of questions: {e['question_count']}"] + timing_lines(e)
        if e["per_question_seconds"]:
            lines.append("When time runs out for each question, you move to the next one automatically and cannot go back.")
        elif not e["allow_back"]:
            lines.append("Going back to the previous question is not possible.")
        lines.append("Each student can take an exam only once.")
        proceed = confirm(view.app, f"Start \"{e['title']}\"", "\n".join(lines), "Start exam")
    if not proceed:
        return
    try:
        aid = view.db.start_attempt(e["id"], view.user["id"])
    except ExaminError as ex:
        return view.toast(str(ex), "error")
    view.go("exam", attempt_id=aid)


def _exam_action(view, e):
    st = e["status"]
    if st in ("available", "in_progress"):
        return ("buttons", [("Continue exam" if st == "in_progress" else "Start exam", lambda x=e: _start_exam_flow(view, x),
                             "blue" if st == "in_progress" else "success")])
    if st == "done":
        return ("buttons", [("View result", lambda a=e["attempt_id"]: view.go("result", attempt_id=a), "secondary")])
    if st == "upcoming" and e["start_at"]:
        return f"Starts: {dates.fmt_datetime(e['start_at'])}"
    return "—"


# ============================================================================== Home
class StudentHome(View):
    def build(self):
        uid = self.user["id"]
        avg, n = self.db.student_average(uid)
        points = self.db.student_points(uid)
        classes = self.db.student_classes(uid)
        exams = self.db.student_exams(uid)
        body = self.page(f"Hello, {self.user['name']}", "Welcome! Here you can see your classes, exams and points.")
        if not classes:
            card = self.section(body, "Join a class to get started",
                                "Get the class code from your teacher or admin and enter it in the \"My classes\" section.")
            Button(card, "Join a class", lambda: self.go("classes"), kind="blue").pack(anchor=D.A_START, padx=18, pady=(0, 16))
        _stat_grid(body, [
            ("My classes", len(classes), T.PURPLE),
            ("Completed exams", n, T.BLUE),
            ("Average score (out of 20)", fmt_score(avg) if avg is not None else "—", T.grade_colors(avg)[0] if avg is not None else T.MUTED),
            ("Exam Points", points, T.PURPLE),
        ])
        todo = [e for e in exams if e["status"] in ("available", "in_progress")]
        card = self.section(body, "Available exams")
        t = DataTable(card, [("Exam", 4), ("Class", 3), ("Questions", 1), ("Status", 2), ("", 3)],
                      empty_text="There are no exams to take right now.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[shorten(e["title"], 32), e["class_name"], e["question_count"], ("chip", *STATUS_CHIP[e["status"]]),
                     _exam_action(self, e)] for e in todo[:6]])
        card = self.section(body, "Latest results")
        t = DataTable(card, [("Exam", 4), ("Class", 3), ("Score (out of 20)", 2), ("Correct of total", 2), ("", 2)],
                      empty_text="You haven't taken any exam yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[shorten(h["title"], 32), h["class_name"], ("score", h["score20"]), f"{h['correct']} of {h['total']}",
                     ("buttons", [("Details", lambda a=h["id"]: self.go("result", attempt_id=a), "secondary")])]
                    for h in self.db.student_history(uid)[:4]])


# ============================================================================== My classes
class StudentClasses(View):
    def build(self):
        body = self.page("My classes", "Join a class by entering its code; you don't need to enter the code again next time.")
        card = self.section(body, "Join a new class")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.code = LtrEntry(row, width=240, on_enter=self.join, placeholder_text="e.g. K7M2QX")
        Field(row, "Class code", lambda p: self.code).pack(side=D.START)
        Button(row, "Join", self.join, width=130).pack(side=D.START, padx=14, pady=(22, 0))
        card = self.section(body, "Joined classes")
        self.table = DataTable(card, [("Class name", 4), ("Joined on", 3), ("Students", 2), ("Exams", 2), ("", 3)],
                               empty_text="You haven't joined any class yet. Get the class code from your teacher.")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        self.table.set_rows([[c["name"], dates.fmt_date(c["joined_at"]), c["student_count"], c["exam_count"],
                              ("buttons", [("Exams in this class", lambda i=c["id"]: self.go("exams", class_id=i), "secondary")])]
                             for c in self.db.student_classes(self.user["id"])])

    def join(self):
        try:
            c = self.db.join_class(self.user["id"], self.code.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.toast(f"You joined class \"{c['name']}\".")
        self.reload()


# ============================================================================== My exams
class StudentExams(View):
    def build(self):
        body = self.page("My exams", "Exams of the classes you have joined.")
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x", padx=10)
        self.menu = FaOptionMenu(top, class_items(self.db, with_all=False) and
                                 [("All classes", None)] + [(c["name"], c["id"]) for c in self.db.student_classes(self.user["id"])],
                                 command=self.fill, width=260)
        if self.params.get("class_id"):
            self.menu.select(self.params["class_id"])
        Field(top, "Show class", lambda p: self.menu).pack(side=D.START)
        card = self.section(body, "Exam list")
        self.table = DataTable(card, [("Exam", 4), ("Class", 3), ("Questions", 1), ("Timing", 6), ("Status", 3), ("", 3)],
                               empty_text="There are no exams to show. (Join a class first or wait for your teacher to create an exam.)")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        self.fill()

    def fill(self, _=None):
        cid = self.menu.value()
        rows = []
        for e in self.db.student_exams(self.user["id"]):
            if cid and e["class_id"] != cid:
                continue
            rows.append([shorten(e["title"], 30), e["class_name"], e["question_count"], "\n".join(timing_lines(e)),
                         ("chip", *STATUS_CHIP[e["status"]]), _exam_action(self, e)])
        self.table.set_rows(rows)


# ============================================================================== History
class StudentHistory(View):
    def build(self):
        body = self.page("Exam history", "All the exams you have taken, in one place.")
        avg, n = self.db.student_average(self.user["id"])
        _stat_grid(body, [("Completed exams", n, T.PURPLE),
                          ("Average (out of 20)", fmt_score(avg) if avg is not None else "—",
                           T.grade_colors(avg)[0] if avg is not None else T.MUTED)])
        card = self.section(body, "Results")
        self.table = DataTable(card, [("Exam", 4), ("Class", 3), ("Date", 3), ("Score (out of 20)", 2), ("Correct of total", 2),
                                      ("Wrong", 1), ("Unanswered", 1), ("Actions", 4)],
                               empty_text="You haven't taken any exam yet.")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        rows = []
        for h in self.db.student_history(self.user["id"]):
            act = [("Details", lambda a=h["id"]: self.go("result", attempt_id=a), "secondary")]
            if h["objected"]:
                act = [("Objection registered", None, "ghost")] + act
            else:
                act = [("I object", lambda e=h["exam_id"]: self.objection(e), "secondary")] + act
            rows.append([shorten(h["title"], 28), h["class_name"], dates.fmt_date(h["finished_at"]), ("score", h["score20"]),
                         f"{h['correct']} of {h['total']}", h["wrong"], h["unanswered"], ("buttons", act)])
        self.table.set_rows(rows)

    def objection(self, exam_id):
        if not confirm(self.app, "Register objection", "Your objection will be sent to the admin. Submit it?", "I object"):
            return
        try:
            self.db.add_objection(exam_id, self.user["id"])
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.toast("Your objection was registered.")
        self.reload()


# ============================================================================== Exam result
class StudentResult(View):
    def build(self):
        a = self.db.attempt_detail(self.params["attempt_id"])
        if not a or a["student_id"] != self.user["id"] or not a["finished_at"]:
            body = self.page("Exam result")
            Banner(body, "This result was not found.", "danger").pack(fill="x", padx=10, pady=10)
            return
        self.a = a
        body = self.page(f"Result of \"{a['title']}\"", f"Class {a['class_name']}  •  {dates.fmt_datetime(a['finished_at'])}")
        fg, bg = T.grade_colors(a["score20"])
        hero = Card(body)
        hero.pack(fill="x", padx=10, pady=8)
        row = ctk.CTkFrame(hero, fg_color="transparent")
        row.pack(pady=22)
        box = ctk.CTkFrame(row, fg_color=bg, corner_radius=20)
        box.pack(side=D.START, padx=20)
        FaLabel(box, fmt_score(a["score20"]), size=56, bold=True, color=fg, anchor="center", justify="center").pack(padx=40, pady=(14, 0))
        FaLabel(box, "Score out of 20", size=15, bold=True, color=fg, anchor="center", justify="center").pack(pady=(0, 14))
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side=D.START, padx=20)
        FaLabel(info, f"{a['correct']} correct answers out of {a['total']} questions", size=22, bold=True).pack(anchor=D.A_START)
        verdict = "Excellent!" if a["score20"] > 14 else ("Good; you can do even better." if a["score20"] > 8 else "Practice more for next time.")
        Muted(info, verdict, size=16).pack(anchor=D.A_START, pady=(6, 0))
        _stat_grid(body, [("Correct answer", a["correct"], T.GREEN), ("Wrong answers", a["wrong"], T.RED),
                          ("Unanswered", a["unanswered"], T.YELLOW), ("Total questions", a["total"], T.PURPLE)])

        card = self.section(body, "Points for this exam (Exam Points)")
        perfect = a["total"] > 0 and a["correct"] == a["total"]
        total = a["base_points"] + a["bonus_points"]
        FaLabel(card, f"{total} points", size=26, bold=True, color=T.PURPLE).pack(anchor=D.A_START, padx=18)
        det = [f"{a['correct']} correct answers × 10 = {a['correct'] * 10} base points"]
        if perfect:
            det.append("All answers were correct: base points doubled!")
        if a["first_bonus"]:
            det.append(f"You were the first to finish the exam perfectly: +{a['bonus_points']} bonus points")
        for d in det:
            FaLabel(card, "•  " + d, size=14, color=T.MUTED, wrap=True).pack(fill="x", padx=18, pady=1)
        ctk.CTkFrame(card, fg_color="transparent", height=12).pack()

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=10)
        if a["objected"]:
            Chip(bar, "Your objection has been registered for the admin", T.BLUE, T.BLUE_BG, size=14).pack(side=D.START)
        else:
            Button(bar, "I object", self.objection, kind="secondary", width=160, height=44).pack(side=D.START)
        Button(bar, "Exam history", lambda: self.go("history"), kind="blue", width=170, height=44).pack(side=D.START, padx=10)
        Button(bar, "Home", lambda: self.go("home"), kind="ghost", height=44).pack(side=D.START)

    def objection(self):
        if not confirm(self.app, "Register objection", "Your objection will be sent to the admin. Submit it?", "I object"):
            return
        try:
            self.db.add_objection(self.a["exam_id"], self.user["id"])
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.toast("Your objection was registered.")
        self.reload()


# ============================================================================== Points
class StudentPoints(View):
    def build(self):
        uid = self.user["id"]
        points = self.db.student_points(uid)
        bonus, tier = self.db.reward_for_points(points)
        nxt = self.db.next_reward(points)
        body = self.page("My points", "Exam Points are summed across all your classes and exams.")
        hero = Card(body)
        hero.pack(fill="x", padx=10, pady=8)
        FaLabel(hero, f"{points}", size=54, bold=True, color=T.PURPLE, anchor="center", justify="center").pack(pady=(16, 0))
        Muted(hero, "Total Exam Points", size=15, anchor="center", justify="center").pack()
        if bonus:
            Chip(hero, f"Current reward: +{fmt_score(bonus)} bonus grade", T.GREEN, T.GREEN_BG, size=15).pack(pady=(10, 0))
        if nxt:
            prev = tier["threshold"] if tier else 0
            frac = (points - prev) / (nxt["threshold"] - prev)
            pb = ctk.CTkProgressBar(hero, width=520, height=14, progress_color=T.PURPLE, fg_color=T.CARD_ALT)
            pb.set(max(0.0, min(1.0, frac)))
            pb.pack(pady=(14, 4))
            Muted(hero, f"{nxt['threshold'] - points} more points until the next reward (+{fmt_score(nxt['bonus_grade'])} bonus grade at {nxt['threshold']} points)",
                  size=14, anchor="center", justify="center").pack(pady=(0, 6))
        elif not self.db.list_rewards():
            Muted(hero, "Your teacher hasn't defined any rewards yet.", size=14, anchor="center", justify="center").pack(pady=6)
        ctk.CTkFrame(hero, fg_color="transparent", height=12).pack()

        card = self.section(body, "Points per exam")
        t = DataTable(card, [("Exam", 4), ("Class", 3), ("Correct of total", 2), ("Base points", 2), ("First-place bonus", 2), ("Total", 1)],
                      empty_text="You haven't earned any points yet. Take an exam!")
        t.pack(fill="x", padx=14, pady=(0, 14))
        rows = []
        for h in self.db.student_history(uid):
            perfect = h["total"] and h["correct"] == h["total"]
            base = f"{h['base_points']}" + ("  (doubled)" if perfect else "")
            rows.append([shorten(h["title"], 28), h["class_name"], f"{h['correct']} of {h['total']}", base,
                         f"+{h['bonus_points']}" if h["first_bonus"] else "—", h["base_points"] + h["bonus_points"]])
        t.set_rows(rows)

        card = self.section(body, "Scoring rules")
        for line in ("10 points for each correct answer.", "If all answers are correct, the points are doubled (e.g. 10 of 10 = 200 points).",
                     "Wrong or unanswered questions have no negative points."):
            FaLabel(card, "•  " + line, size=14, color=T.MUTED, wrap=True).pack(fill="x", padx=18, pady=2)
        ctk.CTkFrame(card, fg_color="transparent", height=10).pack()


# ============================================================================== Account
class StudentAccount(View):
    def build(self):
        body = self.page("My account")
        s = self.db.get_student(self.user["id"])
        card = self.section(body, "Account information")
        for k, v in (("Full name", s["full_name"]), ("Username", s["username"]), ("Student ID", s["id"]),
                     ("Number of classes", len(self.db.student_classes(s["id"])))):
            r = ctk.CTkFrame(card, fg_color="transparent")
            r.pack(fill="x", padx=18, pady=4)
            FaLabel(r, k, size=14, bold=True, color=T.MUTED, width=170).pack(side=D.START)
            FaLabel(r, str(v), size=16, bold=True).pack(side=D.START, padx=10)
        Muted(card, "To change your name or username, talk to your admin or teacher.", size=12).pack(anchor=D.A_START, padx=18, pady=(6, 14))
        card = self.section(body, "Change password")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.old, self.new, self.new2 = (LtrEntry(row, width=220, show="•") for _ in range(3))
        Field(row, "Current password", lambda p: self.old).pack(side=D.START)
        Field(row, "New password", lambda p: self.new).pack(side=D.START, padx=10)
        Field(row, "Repeat new password", lambda p: self.new2).pack(side=D.START)
        Button(row, "Change password", self.change, width=120).pack(side=D.START, padx=14, pady=(22, 0))

    def change(self):
        try:
            self.db.change_password("student", self.user["id"], self.old.get(), self.new.get(), self.new2.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        for e in (self.old, self.new, self.new2):
            e.clear()
        self.toast("Password changed.")


STUDENT_VIEWS = {}


def _register():
    from .views_exam import ExamView
    spec = lambda view, label, menu=True, section=None: dict(view=view, label=label, menu=menu, section=section)
    STUDENT_VIEWS.update({
        "home": spec(StudentHome, "Home"),
        "classes": spec(StudentClasses, "My classes"),
        "exams": spec(StudentExams, "My exams"),
        "history": spec(StudentHistory, "Exam history"),
        "points": spec(StudentPoints, "My points"),
        "account": spec(StudentAccount, "My account"),
        "about": spec(AboutView, "About"),
        "result": spec(StudentResult, "Exam result", menu=False, section="history"),
        "exam": spec(ExamView, "Exam", menu=False, section="exams"),
    })


_register()
