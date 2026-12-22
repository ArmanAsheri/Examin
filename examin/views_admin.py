"""Admin panel: dashboard, classes, students, question bank, settings."""
from datetime import datetime
from tkinter import filedialog

import customtkinter as ctk

from . import dates
from . import theme as T
from .layout import D
from .db import ExaminError
from .fa import fa, shorten
from .views_base import View, class_items
from .widgets import (Banner, Button, Card, Chip, DataTable, Dialog, FaEntry, FaLabel, FaOptionMenu, FaText,
                      Field, LtrEntry, Muted, StatCard, Switch, Title, confirm, fmt_score, notify, score_chip)


def _stat_grid(parent, items):
    """Row of statistic cards."""
    grid = ctk.CTkFrame(parent, fg_color="transparent")
    grid.pack(fill="x", padx=4, pady=4)
    n = len(items)
    for i, item in enumerate(items):
        col = D.col(i, n)
        grid.grid_columnconfigure(col, weight=1, uniform="stat")
        StatCard(grid, *item).grid(row=0, column=col, sticky="nsew", padx=6, pady=4)
    return grid


# ============================================================================== Dashboard
class AdminDashboard(View):
    def build(self):
        d = self.db.admin_dashboard()
        body = self.page("Dashboard", f"Welcome, {self.user['name']}")

        if d["classes"] == 0:
            card = self.section(body, "Quick start", "To get started, do these four steps in order:")
            steps = ctk.CTkFrame(card, fg_color="transparent")
            steps.pack(fill="x", padx=18, pady=(0, 14))
            for i, (txt, target) in enumerate((("1) Create a class", "classes"), ("2) Register students", "students"),
                                              ("3) Enter the questions", "questions"), ("4) Create an exam", "exams"))):
                Button(steps, txt, lambda t=target: self.go(t), kind="secondary").pack(side=D.START, padx=5)

        for w in d["warnings"]:
            pct = round(w["objection_ratio"] * 100)
            Banner(body, f"Warning: in exam \"{w['exam']['title']}\" (class {w['exam']['class_name']}) {pct}% of participants objected ({w['objections']} of {w['participants']}). The questions may need a review.", "warn").pack(fill="x", padx=10, pady=4)
        if d["new_objections"]:
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=4)
            Button(row, "View objections", lambda: self.go("objections"), kind="blue", height=36).pack(side=D.END)
            Banner(row, f"{d['new_objections']} new objection(s) registered.", "info").pack(side=D.START, fill="x", expand=True, padx=D.pad(10, 0))

        avg = d["avg"]
        _stat_grid(body, [
            ("Classes", d["classes"], T.PURPLE),
            ("Students", d["students"], T.BLUE),
            ("Exams", d["exams"], T.PURPLE),
            ("Exam attempts", d["attempts"], T.BLUE),
            ("Avg. score (of 20)", fmt_score(avg) if avg is not None else "—", T.grade_colors(avg)[0] if avg is not None else T.MUTED),
        ])

        quick = ctk.CTkFrame(body, fg_color="transparent")
        quick.pack(fill="x", padx=10, pady=(6, 0))
        for txt, target, kind in (("New class", "classes", "primary"), ("New student", "students", "secondary"),
                                  ("New question", "questions", "secondary"), ("New exam", "exam_edit", "blue")):
            Button(quick, txt, lambda t=target: self.go(t), kind=kind, height=38).pack(side=D.START, padx=4)

        card = self.section(body, "Recent exams")
        t = DataTable(card, [("Exam title", 5), ("Class", 3), ("Participants", 2), ("Average (out of 20)", 2), ("", 2)],
                      empty_text="No exams have been created yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[shorten(e["title"], 34), e["class_name"], e["participants"], ("score", e["avg_score"]),
                     ("buttons", [("Results", lambda i=e["id"]: self.go("results", exam_id=i), "secondary")])]
                    for e in d["recent_exams"]])

        card = self.section(body, "Class activity overview")
        t = DataTable(card, [("Class", 4), ("Student", 2), ("Exam", 2), ("Attempts", 2), ("Average (out of 20)", 2)],
                      empty_text="No classes have been created yet.")
        t.pack(fill="x", padx=14, pady=(0, 14))
        t.set_rows([[c["name"], c["students"], c["exams"], c["attempts"], ("score", c["avg_score"])]
                    for c in d["classes_activity"]])


# ============================================================================== Classes
class AdminClasses(View):
    def build(self):
        body = self.page("Manage classes", "Each class has its own question bank and exams. Give the class code to students so they can join.")
        card = self.section(body, "Create new class")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.name = FaEntry(row, width=360, on_enter=self.add)
        Field(row, "Class name", lambda p: self.name).pack(side=D.START)
        Button(row, "Create class", self.add, width=140).pack(side=D.START, padx=14, pady=(22, 0))

        card = self.section(body, "Classes")
        self.table = DataTable(card, [("Class name", 4), ("Class code", 2), ("Student", 2), ("Questions", 1), ("Exam", 1), ("Actions", 7)],
                               empty_text="You haven't created a class yet. Create one above.")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        self.fill()

    def fill(self):
        rows = []
        for c in self.db.list_classes():
            cid = c["id"]
            rows.append([c["name"], ("chip", c["code"], T.PURPLE, T.PURPLE_BG), c["student_count"], c["question_count"],
                         c["exam_count"],
                         ("buttons", [("Members", lambda i=cid: self.members(i), "secondary"),
                                      ("Copy code", lambda code=c["code"]: self.copy(code), "secondary"),
                                      ("Rename", lambda i=cid: self.rename(i), "secondary"),
                                      ("Delete", lambda i=cid: self.delete(i), "danger")])])
        self.table.set_rows(rows)

    def add(self):
        try:
            self.db.create_class(self.name.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.name.clear()
        self.fill()
        self.toast("Class created.")

    def copy(self, code):
        self.app.clipboard_clear()
        self.app.clipboard_append(code)
        self.toast(f"Class code ({code}) copied.")

    def rename(self, cid):
        c = self.db.get_class(cid)
        d = Dialog(self.app, "Edit class name", 480, 250)
        e = FaEntry(d.body, width=420)
        e.set(c["name"])
        Field(d.body, "Class name", lambda p: e).pack(anchor=D.A_START)

        def save():
            try:
                self.db.rename_class(cid, e.get())
            except ExaminError as ex:
                return self.toast(str(ex), "error")
            d.destroy()
            self.fill()
            self.toast("Class name saved.")

        Button(d.body, "Save", save, width=120).pack(side="bottom", anchor=D.A_START)

    def delete(self, cid):
        c = self.db.get_class(cid)
        if confirm(self.app, "Delete class", f"Class \"{c['name']}\" will be permanently deleted along with all its questions, exams and results. Are you sure?",
                   "Delete class", danger=True):
            self.db.delete_class(cid)
            self.fill()
            self.toast("Class deleted.")

    def members(self, cid):
        c = self.db.get_class(cid)
        d = Dialog(self.app, f"Members of {c['name']}", 640, 520)
        scroll = ctk.CTkScrollableFrame(d.body, fg_color="transparent")
        scroll.pack(fill="both", expand=True)
        table = DataTable(scroll, [("Name", 4), ("Username", 3), ("", 2)], empty_text="No students have joined this class yet.")
        table.pack(fill="x")

        def fill():
            table.set_rows([[m["full_name"], m["username"],
                             ("buttons", [("Remove from class", lambda s=m["id"]: remove(s), "danger")])]
                            for m in self.db.class_members(cid)])

        def remove(sid):
            self.db.remove_member(cid, sid)
            fill()
            self.fill()

        fill()


# ============================================================================== Students
class AdminStudents(View):
    def build(self):
        body = self.page("Manage students", "There is no open registration; a student can only activate their account after you register their username.")
        card = self.section(body, "Register new student")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.name = FaEntry(row, width=300, on_enter=self.add)
        self.uname = LtrEntry(row, width=250, on_enter=self.add, placeholder_text="ArmanAsheri")
        Field(row, "Full name", lambda p: self.name).pack(side=D.START)
        Field(row, "Username (English letters and digits, no spaces or _)", lambda p: self.uname).pack(side=D.START, padx=14)
        Button(row, "Register student", self.add, width=150).pack(side=D.START, pady=(22, 0))

        card = self.section(body, "Student list", "Each student ID is unique and does not change when the name or username is edited.")
        sr = ctk.CTkFrame(card, fg_color="transparent")
        sr.pack(fill="x", padx=18, pady=(0, 8))
        self.search = FaEntry(sr, width=300, on_change=self.fill)
        Field(sr, "Search (name or username)", lambda p: self.search).pack(side=D.START)
        self.table = DataTable(card, [("ID", 2), ("Full name", 4), ("Username", 3), ("Account status", 3), ("Class", 1),
                                      ("Exam", 1), ("Actions", 6)],
                               empty_text="No students have been registered yet.")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        self.fill()

    def fill(self):
        q = self.search.get().lower() if hasattr(self, "search") else ""
        rows = []
        for s in self.db.list_students():
            if q and q not in s["full_name"].lower() and q not in s["username"].lower():
                continue
            status = ("chip", "Active", T.GREEN, T.GREEN_BG) if s["activated"] else \
                ("chip", "Awaiting activation", T.YELLOW, T.YELLOW_BG)
            rows.append([s["id"], s["full_name"], s["username"], status, s["class_count"], s["exam_count"],
                         ("buttons", [("Edit", lambda i=s["id"]: self.edit(i), "secondary"),
                                      ("Reset password", lambda i=s["id"]: self.reset(i), "secondary"),
                                      ("Delete", lambda i=s["id"]: self.delete(i), "danger")])])
        self.table.set_rows(rows)

    def add(self):
        try:
            sid = self.db.add_student(self.name.get(), self.uname.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.name.clear()
        self.uname.clear()
        self.fill()
        self.toast(f"Student registered (ID {sid}). They can now activate their account.")

    def edit(self, sid):
        s = self.db.get_student(sid)
        d = Dialog(self.app, f"Edit student (ID {sid})", 520, 380)
        name = FaEntry(d.body, width=440)
        name.set(s["full_name"])
        user = LtrEntry(d.body, width=440)
        user.set(s["username"])
        Field(d.body, "Full name", lambda p: name).pack(anchor=D.A_START)
        Field(d.body, "Username", lambda p: user,
              hint="Changing the username keeps the ID and all results and history.").pack(anchor=D.A_START, pady=(10, 0))

        def save():
            try:
                self.db.edit_student(sid, name.get(), user.get())
            except ExaminError as e:
                return self.toast(str(e), "error")
            d.destroy()
            self.fill()
            self.toast("Student information saved.")

        Button(d.body, "Save", save, width=120).pack(side="bottom", anchor=D.A_START)

    def reset(self, sid):
        s = self.db.get_student(sid)
        if confirm(self.app, "Reset password", f"The password of \"{s['full_name']}\" will be cleared and they must create a new one from the login page (Activate tab). Their results and history are kept.", "Reset"):
            self.db.reset_student_password(sid)
            self.fill()
            self.toast("Password reset.")

    def delete(self, sid):
        s = self.db.get_student(sid)
        if confirm(self.app, "Delete student", f"\"{s['full_name']}\" will be permanently deleted with all their results and points. If only the name or username is wrong, use \"Edit\" instead of deleting.",
                   "Delete", danger=True):
            self.db.delete_student(sid)
            self.fill()
            self.toast("Student deleted.")


# ============================================================================== Question bank
class AdminQuestions(View):
    def build(self):
        body = self.page("Question bank", "Each class has its own question bank. You write the questions yourself; disabled questions are not used in exams.")
        classes = class_items(self.db)
        if not classes:
            card = self.section(body, "Create a class first")
            Button(card, "Go to class management", lambda: self.go("classes")).pack(padx=18, pady=(0, 16), anchor=D.A_START)
            return
        self.edit_id = None
        cid = self.app.last_class_id if self.app.last_class_id in [v for _, v in classes] else classes[0][1]
        self.cid = cid
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(4, 0))
        self.menu = FaOptionMenu(top, classes, command=self.on_class, width=300)
        self.menu.select(cid)
        Field(top, "Class", lambda p: self.menu).pack(side=D.START)

        self.form = self.section(body, "Add new question")
        self.q = FaText(self.form, height=100, width=700)
        Field(self.form, "Question text", lambda p: self.q, fill="x").pack(anchor=D.A_START, padx=18, pady=(0, 8), fill="x")
        grid = ctk.CTkFrame(self.form, fg_color="transparent")
        grid.pack(fill="x", padx=18)
        self.opts = {}
        for i, L in enumerate("ABCD"):
            self.opts[L] = FaEntry(grid, width=420)
            f = Field(grid, f"Option {L}", lambda p, L=L: self.opts[L])
            f.grid(row=i // 2, column=D.col(i % 2, 2), padx=6, pady=4, sticky=D.A_START)
        grid.grid_columnconfigure((0, 1), weight=1)
        bar = ctk.CTkFrame(self.form, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(8, 16))
        self.correct = FaOptionMenu(bar, [(f"Option {L}", L) for L in "ABCD"], width=160)
        Field(bar, "Correct answer", lambda p: self.correct).pack(side=D.START)
        self.save_btn = Button(bar, "Add question", self.save, width=150)
        self.save_btn.pack(side=D.START, padx=14, pady=(22, 0))
        self.cancel_btn = Button(bar, "Cancel editing", self.cancel_edit, kind="secondary", width=160)

        self.list_card = self.section(body, "Questions in this class")
        self.table = DataTable(self.list_card, [("#", 1), ("Question text", 9), ("Answer", 1), ("Status", 2), ("Actions", 5)],
                               empty_text="This class has no questions yet. Add the first one using the form above.")
        self.table.pack(fill="x", padx=14, pady=(0, 14))
        self.fill()

    def on_class(self, cid):
        self.cid = cid
        self.app.last_class_id = cid
        self.cancel_edit()
        self.fill()

    def fill(self):
        rows = []
        for i, q in enumerate(self.db.list_questions(self.cid), 1):
            st = ("chip", "Active", T.GREEN, T.GREEN_BG) if q["active"] else ("chip", "Disabled", T.MUTED, T.CARD_ALT)
            rows.append([i, shorten(q["text"], 70), q["correct"], st,
                         ("buttons", [("Edit", lambda x=q["id"]: self.edit(x), "secondary"),
                                      ("Disabled" if q["active"] else "Active", lambda x=q["id"]: self.toggle(x), "secondary"),
                                      ("Delete", lambda x=q["id"]: self.delete(x), "danger")])])
        self.table.set_rows(rows)

    def clear_form(self):
        self.q.clear()
        for e in self.opts.values():
            e.clear()
        self.correct.select("A")

    def save(self):
        vals = [self.q.get()] + [self.opts[L].get() for L in "ABCD"] + [self.correct.value()]
        try:
            if self.edit_id:
                self.db.update_question(self.edit_id, *vals)
                self.toast("Question updated.")
            else:
                self.db.add_question(self.cid, *vals)
                self.toast("Question added.")
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.cancel_edit()
        self.fill()

    def edit(self, qid):
        q = self.db.get_question(qid)
        self.edit_id = qid
        self.q.set(q["text"])
        for L in "ABCD":
            self.opts[L].set(q[f"opt_{L.lower()}"])
        self.correct.select(q["correct"])
        from .widgets import set_button_text
        set_button_text(self.save_btn, "Save changes")
        self.cancel_btn.pack(side=D.START, pady=(22, 0))
        self.toast("The question was opened for editing in the form above.", "info")

    def cancel_edit(self):
        from .widgets import set_button_text
        self.edit_id = None
        self.clear_form()
        set_button_text(self.save_btn, "Add question")
        self.cancel_btn.pack_forget()

    def toggle(self, qid):
        self.db.toggle_question(qid)
        self.fill()

    def delete(self, qid):
        if confirm(self.app, "Delete question", "Delete this question from the question bank? (Exams that were already created are not affected.)",
                   "Delete", danger=True):
            self.db.delete_question(qid)
            if self.edit_id == qid:
                self.cancel_edit()
            self.fill()


# ============================================================================== Settings
class AdminSettings(View):
    def build(self):
        body = self.page("Settings")
        card = self.section(body, "Appearance")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        Button(row, "Light theme", lambda: self.theme("light"), kind="secondary").pack(side=D.START, padx=4)
        Button(row, "Dark theme", lambda: self.theme("dark"), kind="secondary").pack(side=D.START, padx=4)

        card = self.section(body, "Admin account")
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 8))
        self.name = FaEntry(row, width=320)
        self.name.set(self.user["name"])
        Field(row, "Display name", lambda p: self.name).pack(side=D.START)
        Button(row, "Save name", self.save_name, width=120).pack(side=D.START, padx=14, pady=(22, 0))
        Muted(card, f"Login username: {self.user['username']}").pack(anchor=D.A_START, padx=18, pady=(0, 8))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        self.old = LtrEntry(row, width=220, show="•")
        self.new = LtrEntry(row, width=220, show="•")
        self.new2 = LtrEntry(row, width=220, show="•")
        Field(row, "Current password", lambda p: self.old).pack(side=D.START)
        Field(row, "New password", lambda p: self.new).pack(side=D.START, padx=10)
        Field(row, "Repeat new password", lambda p: self.new2).pack(side=D.START)
        Button(row, "Change password", self.change_pw, width=120).pack(side=D.START, padx=14, pady=(22, 0))

        card = self.section(body, "Data backup",
                            "All data is stored in a single file (examin.db) next to the program. Make a backup copy from time to time.")
        Muted(card, f"Data file path: {self.db.path}", size=12).pack(anchor=D.A_START, padx=18)
        Button(card, "Save backup copy", self.backup, kind="blue").pack(anchor=D.A_START, padx=18, pady=(8, 16))

        card = self.section(body, "Exam rules (for information only)")
        for line in ("Each exam score is shown out of 20 (e.g. 50 correct out of 100 questions = 10 out of 20), and the number of correct answers out of the total is shown next to it.",
                     "Performance colors: green above 14, yellow above 8 up to 14, red 8 and below.",
                     "Unanswered questions are not counted as wrong and there are no negative marks.",
                     "Objection warning: when more than 50% of an exam's participants object."):
            FaLabel(card, "•  " + line, size=14, color=T.MUTED, wrap=True).pack(fill="x", padx=18, pady=2)
        ctk.CTkFrame(card, fg_color="transparent", height=10).pack()

    def theme(self, mode):
        ctk.set_appearance_mode(mode)
        self.db.set_setting("theme", mode)
        self.app._refresh_theme_btn()
        self.app.after(50, self.app.refresh)

    def save_name(self):
        try:
            self.db.update_admin_name(self.user["id"], self.name.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        self.user["name"] = self.name.get()
        self.app.user_chip.configure(text=fa(f"{self.user['name']}  (Admin)"))
        self.toast("Name saved.")

    def change_pw(self):
        try:
            self.db.change_password("admin", self.user["id"], self.old.get(), self.new.get(), self.new2.get())
        except ExaminError as e:
            return self.toast(str(e), "error")
        for e in (self.old, self.new, self.new2):
            e.clear()
        self.toast("Password changed.")

    def backup(self):
        stamp = dates.fmt_date(datetime.now()).replace("/", "-")
        path = filedialog.asksaveasfilename(defaultextension=".db", initialfile=f"examin-backup-{stamp}.db",
                                            filetypes=[("Examin database", "*.db")])
        if path:
            self.db.backup_to(path)
            self.toast("Backup saved.")


# ============================================================================== About
ABOUT_EN = ("Examin is an educational platform for managing classes and running multiple-choice exams. Teachers can create "
            "classes, register students, manage a separate question bank for each class, and schedule exams with precise "
            "timing rules. Students join classes with their personal accounts, take exams, and review their results, history "
            "and points. Grading, class rankings, the Exam Points system with configurable rewards, and exam objections are "
            "built in to make learning more motivating and assessment fairer.")


class AboutView(View):
    def build(self):
        body = self.page("About")
        card = self.section(body, "Examin  —  Quiz • Learn • Grow")
        FaLabel(card, ABOUT_EN, size=15, wrap=True).pack(fill="x", padx=18, pady=(0, 16))

        card = self.section(body, "Project Info")
        rows = [("Project", "Examin"),
                ("Slogan", "Quiz • Learn • Grow"),
                ("Creators", "Arman Asheri\nAmireza Teymouri"),
                ("City", "Zanjan, Iran"),
                ("Contact & Support", "armanasheri@gmail.com\namirreza.viii@gmail.com")]
        for k, v in rows:
            r = ctk.CTkFrame(card, fg_color="transparent")
            r.pack(fill="x", padx=18, pady=5)
            FaLabel(r, k, size=14, bold=True, color=T.MUTED, width=250).pack(side=D.START, anchor="n")
            FaLabel(r, v, size=15, wrap=True).pack(side=D.START, fill="x", expand=True, padx=10)
        ctk.CTkFrame(card, fg_color="transparent", height=10).pack()


ADMIN_VIEWS = {}


def _register():
    from .views_admin_exams import (AdminExamEditor, AdminExams, AdminObjections, AdminPoints, AdminRanking,
                                    AdminResults)
    spec = lambda view, label, menu=True, section=None: dict(view=view, label=label, menu=menu, section=section)
    ADMIN_VIEWS.update({
        "dashboard": spec(AdminDashboard, "Dashboard"),
        "classes": spec(AdminClasses, "Manage classes"),
        "students": spec(AdminStudents, "Manage students"),
        "exams": spec(AdminExams, "Manage exams"),
        "questions": spec(AdminQuestions, "Question bank"),
        "results": spec(AdminResults, "Exam results"),
        "ranking": spec(AdminRanking, "Rankings"),
        "objections": spec(AdminObjections, "Objections"),
        "points": spec(AdminPoints, "Points & rewards"),
        "settings": spec(AdminSettings, "Settings"),
        "about": spec(AboutView, "About"),
        "exam_edit": spec(AdminExamEditor, "Edit exam", menu=False, section="exams"),
    })


_register()
