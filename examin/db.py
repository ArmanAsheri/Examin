"""Database (SQLite) and all application logic of Examin.

There is no GUI code here, so the logic can be tested on its own.
"""
import hashlib
import os
import random
import re
import secrets
import shutil
import sqlite3
from datetime import datetime, timedelta

DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASS = "admin1234"
USERNAME_RE = re.compile(r"^[A-Za-z0-9]+$")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
FIRST_STUDENT_ID = 100001
OBJECTION_WARN_RATIO = 0.5
SCORE_SCALE = 20  # all scores are shown on a scale of 20

SCHEMA = """
CREATE TABLE IF NOT EXISTS admins(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name TEXT NOT NULL, salt TEXT NOT NULL, pw_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS students(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    salt TEXT, pw_hash TEXT, activated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS classes(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, code TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memberships(
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL, PRIMARY KEY(student_id, class_id));
CREATE TABLE IF NOT EXISTS questions(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    text TEXT NOT NULL, opt_a TEXT NOT NULL, opt_b TEXT NOT NULL,
    opt_c TEXT NOT NULL, opt_d TEXT NOT NULL,
    correct TEXT NOT NULL CHECK(correct IN ('A','B','C','D')),
    active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exams(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    title TEXT NOT NULL, start_at TEXT, end_at TEXT,
    total_seconds INTEGER, per_question_seconds INTEGER,
    allow_back INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exam_questions(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, source_id INTEGER,
    text TEXT NOT NULL, opt_a TEXT NOT NULL, opt_b TEXT NOT NULL,
    opt_c TEXT NOT NULL, opt_d TEXT NOT NULL, correct TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL, finished_at TEXT,
    correct INTEGER NOT NULL DEFAULT 0, wrong INTEGER NOT NULL DEFAULT 0,
    unanswered INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0,
    score20 REAL NOT NULL DEFAULT 0,
    base_points INTEGER NOT NULL DEFAULT 0, bonus_points INTEGER NOT NULL DEFAULT 0,
    first_bonus INTEGER NOT NULL DEFAULT 0,
    UNIQUE(exam_id, student_id));
CREATE TABLE IF NOT EXISTS answers(
    attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
    eq_id INTEGER NOT NULL REFERENCES exam_questions(id) ON DELETE CASCADE,
    choice TEXT, PRIMARY KEY(attempt_id, eq_id));
CREATE TABLE IF NOT EXISTS objections(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0,
    UNIQUE(exam_id, student_id));
CREATE TABLE IF NOT EXISTS rewards(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    threshold INTEGER NOT NULL, bonus_grade REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""


class ExaminError(Exception):
    """An error whose message is shown directly to the user."""


def now():
    return datetime.now().replace(microsecond=0)


def iso(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def parse(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S") if s else None


def _hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 120_000)
    return salt, h.hex()


class DB:
    def __init__(self, path):
        self.path = path
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript(SCHEMA)
        self.con.execute(
            "INSERT INTO sqlite_sequence(name, seq) SELECT 'students', ? "
            "WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name='students')",
            (FIRST_STUDENT_ID - 1,))
        self._seed()
        self.con.commit()

    # ------------------------------------------------------------ Utilities
    def q(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def q1(self, sql, args=()):
        return self.con.execute(sql, args).fetchone()

    def x(self, sql, args=()):
        cur = self.con.execute(sql, args)
        self.con.commit()
        return cur

    def _seed(self):
        if not self.q1("SELECT 1 FROM admins"):
            salt, h = _hash(DEFAULT_ADMIN_PASS)
            self.con.execute("INSERT INTO admins(username, full_name, salt, pw_hash) VALUES(?,?,?,?)",
                             (DEFAULT_ADMIN_USER, "System Admin", salt, h))
        if not self.q1("SELECT 1 FROM settings WHERE key='seeded_rewards'"):
            for thr, bonus in ((500, 0.5), (1000, 1.0), (2000, 2.0)):
                self.con.execute("INSERT INTO rewards(threshold, bonus_grade) VALUES(?,?)", (thr, bonus))
            self.con.execute("INSERT INTO settings(key,value) VALUES('seeded_rewards','1')")
            self.con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('first_bonus_enabled','0')")
            self.con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('first_bonus_points','50')")

    def get_setting(self, key, default=None):
        r = self.q1("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def set_setting(self, key, value):
        self.x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, str(value)))

    def backup_to(self, dest):
        self.con.commit()
        shutil.copyfile(self.path, dest)

    # ------------------------------------------------------------ Login and accounts
    def login(self, username, password):
        username = (username or "").strip()
        if not username or not password:
            raise ExaminError("Enter your username and password.")
        a = self.q1("SELECT * FROM admins WHERE username=?", (username,))
        if a and _hash(password, a["salt"])[1] == a["pw_hash"]:
            return {"role": "admin", "id": a["id"], "name": a["full_name"], "username": a["username"]}
        s = self.q1("SELECT * FROM students WHERE username=?", (username,))
        if s and not s["activated"]:
            raise ExaminError("Your account is not activated yet. Create a password in the \"Activate account\" tab.")
        if s and _hash(password, s["salt"])[1] == s["pw_hash"]:
            self.finalize_expired(s["id"])
            return {"role": "student", "id": s["id"], "name": s["full_name"], "username": s["username"]}
        raise ExaminError("Username or password is incorrect.")

    def admin_uses_default_password(self):
        a = self.q1("SELECT * FROM admins WHERE username=?", (DEFAULT_ADMIN_USER,))
        return bool(a and _hash(DEFAULT_ADMIN_PASS, a["salt"])[1] == a["pw_hash"])

    def activation_status(self, username):
        s = self.q1("SELECT activated FROM students WHERE username=?", ((username or "").strip(),))
        if not s:
            return "missing"
        return "active" if s["activated"] else "pending"

    def activate_student(self, username, password, password2):
        status = self.activation_status(username)
        if status == "missing":
            raise ExaminError("This username has not been registered by the admin. Ask your admin or teacher to register it.")
        if status == "active":
            raise ExaminError("This account is already activated. Please log in.")
        self._check_password(password, password2)
        salt, h = _hash(password)
        self.x("UPDATE students SET salt=?, pw_hash=?, activated=1 WHERE username=?", (salt, h, username.strip()))

    @staticmethod
    def _check_password(p1, p2=None):
        if len(p1 or "") < 4:
            raise ExaminError("Password must be at least 4 characters.")
        if p2 is not None and p1 != p2:
            raise ExaminError("Password and its repeat do not match.")

    def change_password(self, role, uid, old, new, new2):
        table = "admins" if role == "admin" else "students"
        r = self.q1(f"SELECT * FROM {table} WHERE id=?", (uid,))
        if not r or _hash(old or "", r["salt"])[1] != r["pw_hash"]:
            raise ExaminError("Current password is incorrect.")
        self._check_password(new, new2)
        salt, h = _hash(new)
        self.x(f"UPDATE {table} SET salt=?, pw_hash=? WHERE id=?", (salt, h, uid))

    def update_admin_name(self, uid, name):
        name = (name or "").strip()
        if not name:
            raise ExaminError("Name cannot be empty.")
        self.x("UPDATE admins SET full_name=? WHERE id=?", (name, uid))

    # ------------------------------------------------------------ Students
    @staticmethod
    def _valid_username(u):
        u = (u or "").strip()
        if not u:
            raise ExaminError("Enter the username.")
        if not USERNAME_RE.match(u):
            raise ExaminError("Username may only contain English letters and digits (no spaces or _ ). Example: ArmanAsheri")
        return u

    def add_student(self, full_name, username):
        full_name = (full_name or "").strip()
        if not full_name:
            raise ExaminError("Enter the student's full name.")
        username = self._valid_username(username)
        if self.q1("SELECT 1 FROM students WHERE username=?", (username,)) or \
                self.q1("SELECT 1 FROM admins WHERE username=?", (username,)):
            raise ExaminError("This username is already in use.")
        return self.x("INSERT INTO students(full_name, username, created_at) VALUES(?,?,?)",
                      (full_name, username, iso(now()))).lastrowid

    def edit_student(self, sid, full_name, username):
        full_name = (full_name or "").strip()
        if not full_name:
            raise ExaminError("Enter the full name.")
        username = self._valid_username(username)
        if self.q1("SELECT 1 FROM students WHERE username=? AND id<>?", (username, sid)) or \
                self.q1("SELECT 1 FROM admins WHERE username=?", (username,)):
            raise ExaminError("This username is already in use.")
        # Only the name and username change; the id and all records stay untouched.
        self.x("UPDATE students SET full_name=?, username=? WHERE id=?", (full_name, username, sid))

    def reset_student_password(self, sid):
        self.x("UPDATE students SET salt=NULL, pw_hash=NULL, activated=0 WHERE id=?", (sid,))

    def delete_student(self, sid):
        self.x("DELETE FROM students WHERE id=?", (sid,))

    def get_student(self, sid):
        return self.q1("SELECT * FROM students WHERE id=?", (sid,))

    def list_students(self):
        return self.q("""SELECT s.*, (SELECT COUNT(*) FROM memberships m WHERE m.student_id=s.id) AS class_count,
                         (SELECT COUNT(*) FROM attempts a WHERE a.student_id=s.id AND a.finished_at IS NOT NULL) AS exam_count
                         FROM students s ORDER BY s.id""")

    # ------------------------------------------------------------ Classes
    def _new_code(self):
        while True:
            code = "".join(random.choice(CODE_ALPHABET) for _ in range(6))
            if not self.q1("SELECT 1 FROM classes WHERE code=?", (code,)):
                return code

    def create_class(self, name):
        name = (name or "").strip()
        if not name:
            raise ExaminError("Enter the class name.")
        return self.x("INSERT INTO classes(name, code, created_at) VALUES(?,?,?)",
                      (name, self._new_code(), iso(now()))).lastrowid

    def rename_class(self, cid, name):
        name = (name or "").strip()
        if not name:
            raise ExaminError("Enter the class name.")
        self.x("UPDATE classes SET name=? WHERE id=?", (name, cid))

    def delete_class(self, cid):
        self.x("DELETE FROM classes WHERE id=?", (cid,))

    def get_class(self, cid):
        return self.q1("SELECT * FROM classes WHERE id=?", (cid,))

    def list_classes(self):
        return self.q("""SELECT c.*,
            (SELECT COUNT(*) FROM memberships m WHERE m.class_id=c.id) AS student_count,
            (SELECT COUNT(*) FROM exams e WHERE e.class_id=c.id) AS exam_count,
            (SELECT COUNT(*) FROM questions q WHERE q.class_id=c.id) AS question_count
            FROM classes c ORDER BY c.id""")

    def class_members(self, cid):
        return self.q("""SELECT s.* FROM students s JOIN memberships m ON m.student_id=s.id
                         WHERE m.class_id=? ORDER BY s.full_name""", (cid,))

    def remove_member(self, cid, sid):
        self.x("DELETE FROM memberships WHERE class_id=? AND student_id=?", (cid, sid))

    def join_class(self, sid, code):
        code = (code or "").strip().upper()
        if not code:
            raise ExaminError("Enter the class code.")
        c = self.q1("SELECT * FROM classes WHERE code=?", (code,))
        if not c:
            raise ExaminError("No class found with this code. Check the code and try again.")
        if self.q1("SELECT 1 FROM memberships WHERE student_id=? AND class_id=?", (sid, c["id"])):
            raise ExaminError("You have already joined this class.")
        self.x("INSERT INTO memberships(student_id, class_id, joined_at) VALUES(?,?,?)",
               (sid, c["id"], iso(now())))
        return c

    def student_classes(self, sid):
        return self.q("""SELECT c.*, m.joined_at,
            (SELECT COUNT(*) FROM exams e WHERE e.class_id=c.id) AS exam_count,
            (SELECT COUNT(*) FROM memberships mm WHERE mm.class_id=c.id) AS student_count
            FROM classes c JOIN memberships m ON m.class_id=c.id
            WHERE m.student_id=? ORDER BY m.joined_at DESC""", (sid,))

    # ------------------------------------------------------------ Question bank
    @staticmethod
    def _check_question(text, a, b, c, d, correct):
        vals = [(text or "").strip(), (a or "").strip(), (b or "").strip(), (c or "").strip(), (d or "").strip()]
        if not vals[0]:
            raise ExaminError("Enter the question text.")
        if not all(vals[1:]):
            raise ExaminError("All four options (A to D) must be filled in.")
        if correct not in ("A", "B", "C", "D"):
            raise ExaminError("Select the correct answer.")
        return vals

    def add_question(self, class_id, text, a, b, c, d, correct):
        v = self._check_question(text, a, b, c, d, correct)
        return self.x("""INSERT INTO questions(class_id,text,opt_a,opt_b,opt_c,opt_d,correct,created_at)
                         VALUES(?,?,?,?,?,?,?,?)""", (class_id, *v, correct, iso(now()))).lastrowid

    def update_question(self, qid, text, a, b, c, d, correct):
        v = self._check_question(text, a, b, c, d, correct)
        self.x("UPDATE questions SET text=?,opt_a=?,opt_b=?,opt_c=?,opt_d=?,correct=? WHERE id=?", (*v, correct, qid))

    def delete_question(self, qid):
        self.x("DELETE FROM questions WHERE id=?", (qid,))

    def toggle_question(self, qid):
        self.x("UPDATE questions SET active=1-active WHERE id=?", (qid,))

    def get_question(self, qid):
        return self.q1("SELECT * FROM questions WHERE id=?", (qid,))

    def list_questions(self, class_id, only_active=False):
        sql = "SELECT * FROM questions WHERE class_id=?" + (" AND active=1" if only_active else "") + " ORDER BY id"
        return self.q(sql, (class_id,))

    # ------------------------------------------------------------ Exams
    def _check_exam(self, class_id, title, question_ids, start_at, end_at, total_seconds, per_q, allow_back):
        title = (title or "").strip()
        if not class_id:
            raise ExaminError("Select the exam's class.")
        if not title:
            raise ExaminError("Enter the exam title.")
        if not question_ids:
            raise ExaminError("Select at least one question for the exam.")
        if start_at and end_at and parse(end_at) <= parse(start_at):
            raise ExaminError("The access end must be after its start.")
        if total_seconds is not None and total_seconds <= 0:
            raise ExaminError("Total exam time must be greater than zero.")
        if per_q is not None and per_q <= 0:
            raise ExaminError("Time per question must be greater than zero.")
        return title

    def _save_exam_questions(self, exam_id, question_ids):
        self.con.execute("DELETE FROM exam_questions WHERE exam_id=?", (exam_id,))
        pos = 0
        for qid in question_ids:
            q = self.q1("SELECT * FROM questions WHERE id=? AND active=1", (qid,))
            if not q:
                continue  # inactive or deleted questions never enter an exam
            pos += 1
            self.con.execute("""INSERT INTO exam_questions(exam_id,position,source_id,text,opt_a,opt_b,opt_c,opt_d,correct)
                                VALUES(?,?,?,?,?,?,?,?,?)""",
                             (exam_id, pos, qid, q["text"], q["opt_a"], q["opt_b"], q["opt_c"], q["opt_d"], q["correct"]))
        if pos == 0:
            raise ExaminError("The selected questions are disabled. Select at least one enabled question.")

    def create_exam(self, class_id, title, question_ids, start_at=None, end_at=None,
                    total_seconds=None, per_question_seconds=None, allow_back=True):
        title = self._check_exam(class_id, title, question_ids, start_at, end_at, total_seconds,
                                 per_question_seconds, allow_back)
        if per_question_seconds:
            allow_back = False  # with a per-question timer, going back makes no sense
        try:
            eid = self.con.execute("""INSERT INTO exams(class_id,title,start_at,end_at,total_seconds,
                per_question_seconds,allow_back,created_at) VALUES(?,?,?,?,?,?,?,?)""",
                                   (class_id, title, start_at, end_at, total_seconds, per_question_seconds,
                                    1 if allow_back else 0, iso(now()))).lastrowid
            self._save_exam_questions(eid, question_ids)
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return eid

    def update_exam(self, eid, title, question_ids, start_at=None, end_at=None,
                    total_seconds=None, per_question_seconds=None, allow_back=True):
        e = self.get_exam(eid)
        if self.exam_has_attempts(eid):
            raise ExaminError("This exam already has participants and can no longer be edited.")
        title = self._check_exam(e["class_id"], title, question_ids, start_at, end_at, total_seconds,
                                 per_question_seconds, allow_back)
        if per_question_seconds:
            allow_back = False
        try:
            self.con.execute("""UPDATE exams SET title=?,start_at=?,end_at=?,total_seconds=?,
                per_question_seconds=?,allow_back=? WHERE id=?""",
                             (title, start_at, end_at, total_seconds, per_question_seconds,
                              1 if allow_back else 0, eid))
            self._save_exam_questions(eid, question_ids)
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise

    def delete_exam(self, eid):
        self.x("DELETE FROM exams WHERE id=?", (eid,))

    def exam_has_attempts(self, eid):
        return bool(self.q1("SELECT 1 FROM attempts WHERE exam_id=?", (eid,)))

    def get_exam(self, eid):
        return self.q1("""SELECT e.*, c.name AS class_name,
            (SELECT COUNT(*) FROM exam_questions eq WHERE eq.exam_id=e.id) AS question_count
            FROM exams e JOIN classes c ON c.id=e.class_id WHERE e.id=?""", (eid,))

    def exam_questions(self, eid):
        return self.q("SELECT * FROM exam_questions WHERE exam_id=? ORDER BY position", (eid,))

    def list_exams(self, class_id=None):
        sql = """SELECT e.*, c.name AS class_name,
            (SELECT COUNT(*) FROM exam_questions eq WHERE eq.exam_id=e.id) AS question_count,
            (SELECT COUNT(*) FROM attempts a WHERE a.exam_id=e.id AND a.finished_at IS NOT NULL) AS participants,
            (SELECT AVG(a.score20) FROM attempts a WHERE a.exam_id=e.id AND a.finished_at IS NOT NULL) AS avg_score
            FROM exams e JOIN classes c ON c.id=e.class_id"""
        args = ()
        if class_id:
            sql += " WHERE e.class_id=?"
            args = (class_id,)
        return self.q(sql + " ORDER BY e.id DESC", args)

    def exam_participants(self, eid):
        return self.q("""SELECT a.*, s.full_name, s.username FROM attempts a JOIN students s ON s.id=a.student_id
                         WHERE a.exam_id=? AND a.finished_at IS NOT NULL ORDER BY a.score20 DESC, a.finished_at""", (eid,))

    def exam_stats(self, eid):
        rows = self.exam_participants(eid)
        members = self.q1("""SELECT COUNT(*) n FROM memberships m JOIN exams e ON e.class_id=m.class_id
                             WHERE e.id=?""", (eid,))["n"]
        scores = [r["score20"] for r in rows]
        obj = self.q1("SELECT COUNT(*) n FROM objections WHERE exam_id=?", (eid,))["n"]
        return {"participants": len(rows), "members": members,
                "avg": sum(scores) / len(scores) if scores else None,
                "max": max(scores) if scores else None, "min": min(scores) if scores else None,
                "objections": obj,
                "objection_ratio": (obj / len(rows)) if rows else 0.0}

    # ------------------------------------------------------------ Exam status for the student
    def exam_status(self, exam, attempt, at=None):
        at = at or now()
        if attempt and attempt["finished_at"]:
            return "done"
        if attempt:
            return "in_progress"
        if exam["start_at"] and at < parse(exam["start_at"]):
            return "upcoming"
        if exam["end_at"] and at > parse(exam["end_at"]):
            return "closed"
        return "available"

    def student_exams(self, sid):
        self.finalize_expired(sid)
        rows = self.q("""SELECT e.*, c.name AS class_name,
            (SELECT COUNT(*) FROM exam_questions eq WHERE eq.exam_id=e.id) AS question_count,
            a.id AS attempt_id, a.finished_at AS finished_at, a.started_at AS started_at, a.score20 AS score20,
            a.correct AS correct, a.total AS total
            FROM exams e JOIN classes c ON c.id=e.class_id
            JOIN memberships m ON m.class_id=e.class_id AND m.student_id=?
            LEFT JOIN attempts a ON a.exam_id=e.id AND a.student_id=?
            ORDER BY e.id DESC""", (sid, sid))
        out = []
        for r in rows:
            d = dict(r)
            att = {"finished_at": r["finished_at"]} if r["attempt_id"] else None
            d["status"] = self.exam_status(r, att)
            out.append(d)
        return out

    # ------------------------------------------------------------ Taking an exam
    def start_attempt(self, exam_id, sid):
        e = self.get_exam(exam_id)
        if not e:
            raise ExaminError("This exam was not found.")
        if not self.q1("SELECT 1 FROM memberships WHERE student_id=? AND class_id=?", (sid, e["class_id"])):
            raise ExaminError("You are not a member of this exam's class.")
        att = self.q1("SELECT * FROM attempts WHERE exam_id=? AND student_id=?", (exam_id, sid))
        if att and att["finished_at"]:
            raise ExaminError("You have already taken this exam.")
        if att:
            return att["id"]
        status = self.exam_status(e, None)
        if status == "upcoming":
            raise ExaminError("This exam has not started yet.")
        if status == "closed":
            raise ExaminError("Access time for this exam has ended.")
        if e["question_count"] == 0:
            raise ExaminError("This exam has no questions.")
        return self.x("INSERT INTO attempts(exam_id, student_id, started_at) VALUES(?,?,?)",
                      (exam_id, sid, iso(now()))).lastrowid

    def get_attempt(self, attempt_id):
        return self.q1("SELECT * FROM attempts WHERE id=?", (attempt_id,))

    def attempt_answers(self, attempt_id):
        return {r["eq_id"]: r["choice"] for r in
                self.q("SELECT eq_id, choice FROM answers WHERE attempt_id=?", (attempt_id,))}

    def save_answer(self, attempt_id, eq_id, choice):
        a = self.get_attempt(attempt_id)
        if not a or a["finished_at"]:
            return
        self.x("""INSERT INTO answers(attempt_id, eq_id, choice) VALUES(?,?,?)
                  ON CONFLICT(attempt_id, eq_id) DO UPDATE SET choice=excluded.choice""",
               (attempt_id, eq_id, choice))

    def remaining_total_seconds(self, attempt_id):
        a = self.get_attempt(attempt_id)
        e = self.get_exam(a["exam_id"])
        if not e["total_seconds"]:
            return None
        elapsed = (now() - parse(a["started_at"])).total_seconds()
        return max(0, int(e["total_seconds"] - elapsed))

    def finish_attempt(self, attempt_id):
        a = self.get_attempt(attempt_id)
        if not a:
            raise ExaminError("Exam result not found.")
        if a["finished_at"]:
            return self.get_attempt(attempt_id)
        qs = self.exam_questions(a["exam_id"])
        ans = self.attempt_answers(attempt_id)
        correct = wrong = 0
        for q in qs:
            ch = ans.get(q["id"])
            if ch is None:
                continue
            if ch == q["correct"]:
                correct += 1
            else:
                wrong += 1
        total = len(qs)
        unanswered = total - correct - wrong  # unanswered is not counted as wrong
        score = round(correct / total * SCORE_SCALE, 2) if total else 0.0
        base = correct * 10
        perfect = total > 0 and correct == total
        if perfect:
            base *= 2
        bonus, first = 0, 0
        if perfect and self.get_setting("first_bonus_enabled") == "1":
            taken = self.q1("SELECT 1 FROM attempts WHERE exam_id=? AND first_bonus=1", (a["exam_id"],))
            if not taken:
                bonus = int(self.get_setting("first_bonus_points", "0") or 0)
                first = 1
        self.x("""UPDATE attempts SET finished_at=?, correct=?, wrong=?, unanswered=?, total=?, score20=?,
                  base_points=?, bonus_points=?, first_bonus=? WHERE id=?""",
               (iso(now()), correct, wrong, unanswered, total, score, base, bonus, first, attempt_id))
        return self.get_attempt(attempt_id)

    def finalize_expired(self, sid=None):
        """Automatically submits unfinished exams whose total time has run out."""
        sql = """SELECT a.id, a.started_at, e.total_seconds FROM attempts a JOIN exams e ON e.id=a.exam_id
                 WHERE a.finished_at IS NULL AND e.total_seconds IS NOT NULL"""
        args = ()
        if sid:
            sql += " AND a.student_id=?"
            args = (sid,)
        for r in self.q(sql, args):
            if (now() - parse(r["started_at"])).total_seconds() >= r["total_seconds"]:
                self.finish_attempt(r["id"])

    def attempt_detail(self, attempt_id):
        return self.q1("""SELECT a.*, e.title, e.class_id, c.name AS class_name, s.full_name,
            (SELECT 1 FROM objections o WHERE o.exam_id=a.exam_id AND o.student_id=a.student_id) AS objected
            FROM attempts a JOIN exams e ON e.id=a.exam_id JOIN classes c ON c.id=e.class_id
            JOIN students s ON s.id=a.student_id WHERE a.id=?""", (attempt_id,))

    def student_history(self, sid):
        return self.q("""SELECT a.*, e.title, c.name AS class_name,
            (SELECT 1 FROM objections o WHERE o.exam_id=a.exam_id AND o.student_id=a.student_id) AS objected
            FROM attempts a JOIN exams e ON e.id=a.exam_id JOIN classes c ON c.id=e.class_id
            WHERE a.student_id=? AND a.finished_at IS NOT NULL ORDER BY a.finished_at DESC""", (sid,))

    # ------------------------------------------------------------ Objections
    def add_objection(self, exam_id, sid):
        att = self.q1("SELECT finished_at FROM attempts WHERE exam_id=? AND student_id=?", (exam_id, sid))
        if not att or not att["finished_at"]:
            raise ExaminError("You can only object after the exam is finished.")
        if self.q1("SELECT 1 FROM objections WHERE exam_id=? AND student_id=?", (exam_id, sid)):
            raise ExaminError("Your objection has already been registered.")
        self.x("INSERT INTO objections(exam_id, student_id, created_at) VALUES(?,?,?)",
               (exam_id, sid, iso(now())))

    def list_objections(self):
        return self.q("""SELECT o.*, e.title, c.name AS class_name, s.full_name, s.username
            FROM objections o JOIN exams e ON e.id=o.exam_id JOIN classes c ON c.id=e.class_id
            JOIN students s ON s.id=o.student_id ORDER BY o.id DESC""")

    def objection_summary(self):
        """For every exam with objections: objection count, participants, percentage and warning (over 50%)."""
        out = []
        for e in self.q("""SELECT DISTINCT e.id FROM exams e JOIN objections o ON o.exam_id=e.id"""):
            ex = self.get_exam(e["id"])
            st = self.exam_stats(e["id"])
            out.append({"exam": ex, **st, "warn": st["objection_ratio"] > OBJECTION_WARN_RATIO})
        out.sort(key=lambda r: -r["objection_ratio"])
        return out

    def unseen_objections(self):
        return self.q1("SELECT COUNT(*) n FROM objections WHERE seen=0")["n"]

    def mark_objections_seen(self):
        self.x("UPDATE objections SET seen=1 WHERE seen=0")

    # ------------------------------------------------------------ Ranking
    def class_ranking(self, class_id):
        """Ranking by the average score (out of 20) in that class.
        A student who has not taken any exam has no rank and is not counted as zero."""
        rows = self.q("""SELECT s.id, s.full_name, s.username,
            (SELECT AVG(a.score20) FROM attempts a JOIN exams e ON e.id=a.exam_id
              WHERE a.student_id=s.id AND e.class_id=? AND a.finished_at IS NOT NULL) AS avg_score,
            (SELECT COUNT(*) FROM attempts a JOIN exams e ON e.id=a.exam_id
              WHERE a.student_id=s.id AND e.class_id=? AND a.finished_at IS NOT NULL) AS exam_count
            FROM students s JOIN memberships m ON m.student_id=s.id WHERE m.class_id=?""",
                      (class_id, class_id, class_id))
        ranked = sorted([dict(r) for r in rows if r["exam_count"] > 0], key=lambda r: (-r["avg_score"], r["full_name"]))
        prev, rank = None, 0
        for i, r in enumerate(ranked, 1):
            if r["avg_score"] != prev:
                rank, prev = i, r["avg_score"]
            r["rank"] = rank
            r["points"] = self.student_points(r["id"])
            r["bonus"] = self.reward_for_points(r["points"])[0]
        unranked = [dict(r) for r in rows if r["exam_count"] == 0]
        return ranked, unranked

    def student_average(self, sid):
        r = self.q1("SELECT AVG(score20) v, COUNT(*) n FROM attempts WHERE student_id=? AND finished_at IS NOT NULL", (sid,))
        return r["v"], r["n"]

    # ------------------------------------------------------------ Exam Points and rewards
    def student_points(self, sid):
        r = self.q1("""SELECT COALESCE(SUM(base_points + bonus_points),0) p FROM attempts
                       WHERE student_id=? AND finished_at IS NOT NULL""", (sid,))
        return int(r["p"])

    def points_leaderboard(self):
        rows = self.q("""SELECT s.id, s.full_name, s.username,
            COALESCE((SELECT SUM(a.base_points + a.bonus_points) FROM attempts a
                      WHERE a.student_id=s.id AND a.finished_at IS NOT NULL),0) AS points,
            (SELECT COUNT(*) FROM attempts a WHERE a.student_id=s.id AND a.finished_at IS NOT NULL) AS exam_count
            FROM students s ORDER BY points DESC, s.full_name""")
        out, prev, rank = [], None, 0
        for i, r in enumerate(rows, 1):
            d = dict(r)
            if d["exam_count"] == 0:
                continue
            if d["points"] != prev:
                rank, prev = i, d["points"]
            d["rank"] = rank
            d["bonus"], d["tier"] = self.reward_for_points(d["points"])
            out.append(d)
        return out

    def list_rewards(self):
        return self.q("SELECT * FROM rewards ORDER BY threshold")

    def add_reward(self, threshold, bonus_grade):
        try:
            threshold = int(threshold)
            bonus_grade = float(str(bonus_grade).replace(".", ".").replace(",", "."))
        except (TypeError, ValueError):
            raise ExaminError("Threshold and bonus grade must be numbers.")
        if threshold <= 0 or bonus_grade <= 0:
            raise ExaminError("Threshold and bonus grade must be greater than zero.")
        return self.x("INSERT INTO rewards(threshold, bonus_grade) VALUES(?,?)", (threshold, bonus_grade)).lastrowid

    def update_reward(self, rid, threshold, bonus_grade):
        try:
            threshold = int(threshold)
            bonus_grade = float(str(bonus_grade).replace(".", ".").replace(",", "."))
        except (TypeError, ValueError):
            raise ExaminError("Threshold and bonus grade must be numbers.")
        if threshold <= 0 or bonus_grade <= 0:
            raise ExaminError("Threshold and bonus grade must be greater than zero.")
        self.x("UPDATE rewards SET threshold=?, bonus_grade=? WHERE id=?", (threshold, bonus_grade, rid))

    def toggle_reward(self, rid):
        self.x("UPDATE rewards SET active=1-active WHERE id=?", (rid,))

    def delete_reward(self, rid):
        self.x("DELETE FROM rewards WHERE id=?", (rid,))

    def reward_for_points(self, points):
        """The highest active reward whose threshold the student has reached; (extra score, reward row)."""
        best = self.q1("""SELECT * FROM rewards WHERE active=1 AND threshold<=?
                          ORDER BY threshold DESC LIMIT 1""", (points,))
        return (best["bonus_grade"], best) if best else (0.0, None)

    def next_reward(self, points):
        return self.q1("SELECT * FROM rewards WHERE active=1 AND threshold>? ORDER BY threshold LIMIT 1", (points,))

    def set_first_bonus(self, enabled, points):
        try:
            points = int(points)
        except (TypeError, ValueError):
            raise ExaminError("Bonus value must be a number.")
        if points < 0:
            raise ExaminError("Bonus value cannot be negative.")
        self.set_setting("first_bonus_enabled", "1" if enabled else "0")
        self.set_setting("first_bonus_points", points)

    # ------------------------------------------------------------ Dashboard
    def admin_dashboard(self):
        n = lambda sql: self.q1(sql)["n"]
        avg = self.q1("SELECT AVG(score20) v FROM attempts WHERE finished_at IS NOT NULL")["v"]
        return {
            "classes": n("SELECT COUNT(*) n FROM classes"),
            "students": n("SELECT COUNT(*) n FROM students"),
            "exams": n("SELECT COUNT(*) n FROM exams"),
            "attempts": n("SELECT COUNT(*) n FROM attempts WHERE finished_at IS NOT NULL"),
            "avg": avg,
            "new_objections": self.unseen_objections(),
            "recent_exams": self.list_exams()[:6],
            "classes_activity": self.q("""SELECT c.id, c.name,
                (SELECT COUNT(*) FROM memberships m WHERE m.class_id=c.id) AS students,
                (SELECT COUNT(*) FROM exams e WHERE e.class_id=c.id) AS exams,
                (SELECT COUNT(*) FROM attempts a JOIN exams e ON e.id=a.exam_id
                  WHERE e.class_id=c.id AND a.finished_at IS NOT NULL) AS attempts,
                (SELECT AVG(a.score20) FROM attempts a JOIN exams e ON e.id=a.exam_id
                  WHERE e.class_id=c.id AND a.finished_at IS NOT NULL) AS avg_score
                FROM classes c ORDER BY c.id"""),
            "warnings": [r for r in self.objection_summary() if r["warn"]],
        }
