"""Automated tests for the application logic (no GUI). Run: python tests/test_logic.py"""
import os
import sys
import tempfile
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from examin import db as D
from examin import dates


def expect_error(fn, *a, **k):
    try:
        fn(*a, **k)
    except D.ExaminError as e:
        return str(e)
    raise AssertionError("an error was expected")


def make_exam(db, cid, n_questions, **kw):
    qids = [db.add_question(cid, f"Question {i}", "a", "b", "c", "d", "A") for i in range(n_questions)]
    return db.create_exam(cid, kw.pop("title", "Exam"), qids, **kw), qids


def answer(db, aid, eid, picks):
    """picks: list of 'A'/'B'/.../None in question order"""
    for q, p in zip(db.exam_questions(eid), picks):
        if p:
            db.save_answer(aid, q["id"], p)
    return db.finish_attempt(aid)


def main():
    assert dates.fmt_datetime("2026-12-21 09:05") == "2026-12-21  09:05"

    path = os.path.join(tempfile.mkdtemp(), "t.db")
    db = D.DB(path)

    # ---- Admin account and registration
    assert db.login("admin", "admin1234")["role"] == "admin"
    expect_error(db.login, "admin", "wrong")
    s1 = db.add_student("Arman Asheri", "ArmanAsheri")
    assert s1 == 100001, s1
    s2 = db.add_student("Amirreza Teymouri", "AmirrezaTeymouri")
    assert s2 == 100002
    expect_error(db.add_student, "x", "armanasheri")           # uniqueness (case-insensitive)
    expect_error(db.add_student, "x", "Arman_Asheri")          # underscore not allowed
    expect_error(db.add_student, "x", "Arman Asheri")          # space not allowed
    expect_error(db.login, "ArmanAsheri", "1234")              # not activated yet
    assert db.activation_status("nobody") == "missing"
    expect_error(db.activate_student, "nobody", "1234", "1234")
    expect_error(db.activate_student, "ArmanAsheri", "1234", "9999")
    db.activate_student("ArmanAsheri", "pass1234", "pass1234")
    db.activate_student("AmirrezaTeymouri", "pass1234", "pass1234")
    assert db.login("ArmanAsheri", "pass1234")["id"] == s1
    expect_error(db.activate_student, "ArmanAsheri", "x1234", "x1234")  # activating twice is not allowed
    s3 = db.add_student("Third", "Third")
    db.activate_student("Third", "pass1234", "pass1234")

    # ---- Classes
    c1 = db.create_class("Math")
    c2 = db.create_class("Physics")
    code1 = db.get_class(c1)["code"]
    assert len(code1) == 6 and code1 != db.get_class(c2)["code"]
    expect_error(db.join_class, s1, "ZZZZZZ")
    db.join_class(s1, code1.lower())
    db.join_class(s2, code1)
    db.join_class(s3, code1)
    db.join_class(s1, db.get_class(c2)["code"])                 # member of several classes
    expect_error(db.join_class, s1, code1)
    assert len(db.student_classes(s1)) == 2

    # ---- Questions and exam (10 questions; the inactive one is not used)
    qids = [db.add_question(c1, f"Question {i}", "one", "two", "three", "four", "A") for i in range(11)]
    db.toggle_question(qids[10])
    expect_error(db.add_question, c1, "", "a", "b", "c", "d", "A")
    expect_error(db.add_question, c1, "q", "a", "", "c", "d", "A")
    eid = db.create_exam(c1, "First exam", qids, total_seconds=600)
    eqs = db.exam_questions(eid)
    assert len(eqs) == 10, len(eqs)                              # the inactive question was not included
    expect_error(db.create_exam, c2, "Empty", [])
    # if a bank question changes, the created exam stays the same
    db.update_question(qids[0], "Edited", "x", "y", "z", "w", "B")
    assert db.exam_questions(eid)[0]["text"] == "Question 0"

    # ---- Scoring: 6 correct, 2 wrong, 2 unanswered
    a1 = db.start_attempt(eid, s1)
    r = answer(db, a1, eid, ["A"] * 6 + ["B", "C"] + [None, None])
    assert (r["correct"], r["wrong"], r["unanswered"], r["total"]) == (6, 2, 2, 10)
    assert r["score20"] == 12.0                                  # 6 of 10 => 12 of 20
    assert r["base_points"] == 60 and r["bonus_points"] == 0
    expect_error(db.start_attempt, eid, s1)                      # taking the exam twice is not allowed

    # ---- Double points for all correct, first-finisher bonus
    db.set_first_bonus(True, 50)
    a2 = db.start_attempt(eid, s2)
    r2 = answer(db, a2, eid, ["A"] * 10)
    assert r2["score20"] == 20.0 and r2["base_points"] == 200 and r2["bonus_points"] == 50
    a3 = db.start_attempt(eid, s3)
    r3 = answer(db, a3, eid, ["A"] * 10)
    assert r3["base_points"] == 200 and r3["bonus_points"] == 0   # only the first student gets the bonus
    assert db.student_points(s2) == 250 and db.student_points(s3) == 200

    # the fastest student has one wrong answer => the bonus goes to the next eligible student
    eid2, _ = make_exam(db, c1, 4, title="Second exam")
    ar = db.start_attempt(eid2, s1)
    rr = answer(db, ar, eid2, ["A", "A", "A", "B"])
    assert rr["bonus_points"] == 0
    ar = db.start_attempt(eid2, s2)
    rr = answer(db, ar, eid2, ["A"] * 4)
    assert rr["bonus_points"] == 50 and rr["base_points"] == 80
    ar = db.start_attempt(eid2, s3)
    answer(db, ar, eid2, ["A"] * 4)
    assert db.get_attempt(ar)["bonus_points"] == 0
    # bonus disabled
    db.set_first_bonus(False, 50)
    eid3, _ = make_exam(db, c1, 3, title="Third")
    ar = db.start_attempt(eid3, s1)
    assert answer(db, ar, eid3, ["A"] * 3)["bonus_points"] == 0

    # ---- Spec table examples: 10 of 10 => 200, 15 of 15 => 300
    eid15, _ = make_exam(db, c2, 15, title="Fifteen")
    ar = db.start_attempt(eid15, s1)
    assert answer(db, ar, eid15, ["A"] * 15)["base_points"] == 300
    # user example: 50 of 100 => 10 of 20
    eid100, _ = make_exam(db, c2, 100, title="Hundred")
    ar = db.start_attempt(eid100, s1)
    r = answer(db, ar, eid100, ["A"] * 50 + ["B"] * 50)
    assert r["score20"] == 10.0 and (r["correct"], r["total"]) == (50, 100)

    # ---- Ranking: average within the class, no rank for someone with no exam
    s4 = db.add_student("No exam", "NoExam")
    db.activate_student("NoExam", "pass1234", "pass1234")
    db.join_class(s4, code1)
    ranked, unranked = db.class_ranking(c1)
    assert [r["id"] for r in ranked][0] in (s2, s3) and ranked[0]["avg_score"] == 20.0
    assert any(r["id"] == s4 for r in unranked) and all(r["id"] != s4 for r in ranked)
    assert ranked[0]["rank"] == 1 and ranked[1]["rank"] == 1 and ranked[2]["rank"] == 3  # equal rank
    avg_s1 = [r for r in ranked if r["id"] == s1][0]["avg_score"]
    assert abs(avg_s1 - (12.0 + 15.0 + 20.0) / 3) < 0.01, avg_s1   # average of the three Math-class exams (12, 15, 20)

    # ---- Coloring on a scale of 20
    from examin import theme
    assert theme.grade_colors(14.01)[0] == theme.GREEN and theme.grade_colors(14)[0] == theme.YELLOW
    assert theme.grade_colors(8.01)[0] == theme.YELLOW and theme.grade_colors(8)[0] == theme.RED

    # ---- Rewards
    assert db.reward_for_points(499)[0] == 0 and db.reward_for_points(500)[0] == 0.5
    assert db.reward_for_points(1000)[0] == 1.0 and db.reward_for_points(5000)[0] == 2.0
    assert db.next_reward(600)["threshold"] == 1000
    rid = db.add_reward(100, 0.25)
    assert db.reward_for_points(150)[0] == 0.25
    db.toggle_reward(rid)
    assert db.reward_for_points(150)[0] == 0
    expect_error(db.add_reward, "abc", 1)

    # ---- Objections
    expect_error(db.add_objection, eid, s4)                      # someone who did not take the exam
    db.add_objection(eid, s1)
    expect_error(db.add_objection, eid, s1)                      # duplicate
    st = db.exam_stats(eid)
    assert st["participants"] == 3 and st["objections"] == 1 and abs(st["objection_ratio"] - 1 / 3) < 1e-9
    assert not db.admin_dashboard()["warnings"]
    db.add_objection(eid, s2)                                    # 2 of 3 > 50%
    assert db.admin_dashboard()["warnings"] and db.unseen_objections() == 2
    db.mark_objections_seen()
    assert db.unseen_objections() == 0

    # ---- Editing a username: id and records are kept
    db.edit_student(s1, "Arman Asheri", "ArmanA")
    assert db.login("ArmanA", "pass1234")["id"] == s1
    assert len(db.student_history(s1)) == 5
    expect_error(db.login, "ArmanAsheri", "pass1234")
    expect_error(db.edit_student, s1, "x", "AmirrezaTeymouri")

    # ---- Access window
    future = D.iso(D.now() + timedelta(hours=2))
    past = D.iso(D.now() - timedelta(hours=2))
    e_up, _ = make_exam(db, c1, 2, title="Future", start_at=future)
    e_cl, _ = make_exam(db, c1, 2, title="Past", end_at=past)
    e_ok, _ = make_exam(db, c1, 2, title="Now", start_at=past, end_at=future)
    expect_error(db.start_attempt, e_up, s4)
    expect_error(db.start_attempt, e_cl, s4)
    db.start_attempt(e_ok, s4)
    status = {r["title"]: r["status"] for r in db.student_exams(s4)}
    assert status["Future"] == "upcoming" and status["Past"] == "closed" and status["Now"] == "in_progress"
    expect_error(db.create_exam, c1, "Bad", qids[:2], start_at=future, end_at=past)

    # ---- Automatic finish when the total time ends
    e_t, _ = make_exam(db, c1, 3, title="Timed", total_seconds=60)
    at = db.start_attempt(e_t, s3)
    db.save_answer(at, db.exam_questions(e_t)[0]["id"], "A")
    db.con.execute("UPDATE attempts SET started_at=? WHERE id=?", (D.iso(D.now() - timedelta(seconds=120)), at))
    db.con.commit()
    assert db.remaining_total_seconds(at) == 0
    db.finalize_expired(s3)
    f = db.get_attempt(at)
    assert f["finished_at"] and (f["correct"], f["unanswered"]) == (1, 2)

    # ---- An exam with participants cannot be edited; a per-question timer disables going back
    expect_error(db.update_exam, eid, "x", qids[:2])
    e_pq, _ = make_exam(db, c1, 2, title="Timer", per_question_seconds=20)
    assert db.get_exam(e_pq)["allow_back"] == 0
    db.update_exam(e_pq, "Timer2", qids[:3], total_seconds=300)
    assert db.get_exam(e_pq)["title"] == "Timer2" and len(db.exam_questions(e_pq)) == 3

    # ---- Deleting a class/student removes everything that depends on it
    db.delete_student(s4)
    db.delete_class(c2)
    assert not db.q("SELECT 1 FROM questions WHERE class_id=?", (c2,))
    assert db.q1("SELECT COUNT(*) n FROM attempts WHERE student_id=?", (s4,))["n"] == 0

    # ---- Password change
    db.change_password("admin", 1, "admin1234", "newpass9", "newpass9")
    assert db.login("admin", "newpass9")
    expect_error(db.change_password, "admin", 1, "bad", "abcd", "abcd")

    # ---- Empty data must not cause errors
    empty = D.DB(os.path.join(tempfile.mkdtemp(), "e.db"))
    d = empty.admin_dashboard()
    assert d["avg"] is None and d["classes"] == 0
    assert empty.points_leaderboard() == [] and empty.create_class("x")
    print("All logic tests passed ✓")


if __name__ == "__main__":
    main()
