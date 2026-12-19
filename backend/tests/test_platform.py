import json
from datetime import datetime, timedelta, timezone

import pytest

from app.services import (content, exam, finance, founder, notify, reports, settings as sysset,
                          structure, student, teacher)
from app.services.common import normalize_uz
from conftest import code_of


def past(h):
    return (datetime.now(timezone.utc) - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def answer_all(db, sid, att, correct=True, only=None):
    """Imtihon ekranidagi savollar uchun to'g'ri yoki noto'g'ri javob yuboradi (kalitni bazadan o'qiydi)."""
    for r in db.execute("SELECT * FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (att,)).fetchall():
        c = json.loads(r["content"])
        if only is not None and r["order_number"] > only:
            break
        if db.execute("SELECT 1 FROM attempt_answers WHERE attempt_id=? AND question_id=?", (att, r["question_id"])).fetchone():
            continue                                    # har savolga bir marta javob beriladi
        sel = c["correct"] if correct else [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]
        exam.answer(db, sid, att, r["question_id"], sel)


# =============================================================== struktura va moliya

def test_enroll_creates_contract_with_frozen_price(w):
    db = w.db
    c = finance.get_contract(db, w.e1["contract"]["id"])
    assert c["total_amount_uzs"] == 2_000_000 and c["balance_uzs"] == 2_000_000
    assert c["contract_number"].startswith("BAM-2026-")
    finance.set_price(db, w.f, w.course, 2_500_000)                     # yangi narx
    assert finance.get_contract(db, c["id"])["total_amount_uzs"] == 2_000_000   # eskisi o'zgarmaydi


def test_branch_specific_price_wins(w):
    db = w.db
    finance.set_price(db, w.f, w.course, 1_800_000, branch_id=w.branch2)
    assert finance.price_for(db, w.course, w.branch2, __import__("datetime").date.today().isoformat()) == 1_800_000
    assert finance.price_for(db, w.course, w.branch, __import__("datetime").date.today().isoformat()) == 2_000_000


def test_enroll_without_price_rejected(w):
    c2 = structure.create_course(w.db, w.f, "A1 toifa", "A1", 30)["id"]
    s = w.user("yangi", "student", "Y", "Z", "2006-01-01", "2026-11-05")
    assert code_of(structure.enroll_student, w.db, w.f, s, c2, w.branch, None) == "price_missing"
    r = structure.enroll_student(w.db, w.f, s, c2, w.branch, None, price_uzs=500_000)   # qo'lda summa bilan mumkin
    assert r["contract"]["total_amount_uzs"] == 500_000


def test_double_enrollment_blocked(w):
    assert code_of(structure.enroll_student, w.db, w.f, w.s1, w.course, w.branch, w.g1) == "conflict"


def test_group_must_belong_to_branch(w):
    s = w.user("xyz1", "student", "X", "Y", "2006-01-01", "2026-11-05")
    c2 = structure.create_course(w.db, w.f, "C", "C", 10)["id"]
    finance.set_price(w.db, w.f, c2, 100)
    assert code_of(structure.enroll_student, w.db, w.f, s, c2, w.branch2, w.g1) == "validation"


def test_payments_balance_overpayment_and_idempotency(w):
    db, cid = w.db, w.e1["contract"]["id"]
    finance.record_payment(db, w.f, cid, 500_000, "cash", idempotency_key="k1")
    dup = finance.record_payment(db, w.f, cid, 500_000, "cash", idempotency_key="k1")   # takroriy so'rov
    assert dup["duplicate"] is True
    assert finance.get_contract(db, cid)["balance_uzs"] == 1_500_000
    assert code_of(finance.record_payment, db, w.f, cid, 1_500_001) == "overpayment"
    assert code_of(finance.record_payment, db, w.f, cid, 0) == "validation"
    assert code_of(finance.record_payment, db, w.f, cid, 100, "bitcoin") == "validation"
    finance.record_payment(db, w.f, cid, 1_500_000)
    assert finance.get_contract(db, cid)["balance_uzs"] == 0


def test_reversal_restores_debt_and_cannot_exceed(w):
    db, cid = w.db, w.e1["contract"]["id"]
    p = finance.record_payment(db, w.f, cid, 800_000)["id"]
    finance.reverse_payment(db, w.f, p, 300_000, "Xato kiritilgan")
    assert finance.get_contract(db, cid)["balance_uzs"] == 2_000_000 - 800_000 + 300_000
    assert code_of(finance.reverse_payment, db, w.f, p, 600_000, "ko'p") == "over_refund"
    assert code_of(finance.reverse_payment, db, w.f, p, 100, "") == "validation"
    assert db.execute("SELECT COUNT(*) FROM audit_logs WHERE action='payment.reverse'").fetchone()[0] == 1


def test_discount_and_report(w):
    db = w.db
    s = w.user("disc", "student", "D", "S", "2006-01-01", "2026-11-05")
    r = structure.enroll_student(db, w.f, s, w.course, w.branch2, None, discount_uzs=200_000)
    assert finance.get_contract(db, r["contract"]["id"])["balance_uzs"] == 1_800_000
    assert code_of(structure.enroll_student, db, w.f, w.user("dis2", "student", "D", "T", "2006-01-01", "2026-11-05"),
                   w.course, w.branch, None, discount_uzs=3_000_000) == "validation"
    finance.record_payment(db, w.f, w.e1["contract"]["id"], 1_000_000)
    finance.add_expense(db, w.f, w.branch, 300_000, "Ijara")
    rep = finance.report(db)
    assert rep["income_uzs"] == 1_000_000 and rep["expenses_uzs"] == 300_000 and rep["net_uzs"] == 700_000
    assert rep["contracts"] == 4 and rep["fully_paid"] == 0 and rep["debt_total_uzs"] == 4 * 2_000_000 - 200_000 - 1_000_000   # xato yozilish rollback bo'ldi
    assert rep["today_income_uzs"] == 1_000_000
    assert len(rep["by_branch"]) == 2
    csv_text = reports.debtors_csv(db)
    assert "BAM-2026" in csv_text and csv_text.count("\n") == 5


def test_student_sees_only_own_finance(w):
    finance.record_payment(w.db, w.f, w.e1["contract"]["id"], 100_000)
    mine = finance.student_finance(w.db, w.s1)
    assert len(mine) == 1 and mine[0]["student_id"] == w.s1 and mine[0]["payments"][0]["amount_uzs"] == 100_000
    assert all(c["student_id"] == w.s2 for c in finance.student_finance(w.db, w.s2))


def test_move_student_keeps_history_and_payments(w):
    db = w.db
    finance.record_payment(db, w.f, w.e1["contract"]["id"], 100_000)
    structure.move_student(db, w.f, w.s1, group_id=w.g2)
    assert db.execute("SELECT COUNT(*) FROM group_members WHERE student_id=?", (w.s1,)).fetchone()[0] == 2   # tarix saqlanadi
    assert db.execute("SELECT COUNT(*) FROM group_members WHERE student_id=? AND left_at IS NULL", (w.s1,)).fetchone()[0] == 1
    assert finance.get_contract(db, w.e1["contract"]["id"])["paid_uzs"] == 100_000
    assert code_of(structure.move_student, db, w.f, w.s1) == "validation"


# =============================================================== kontent

def test_question_validation(w):
    bad = [
        {"text": "", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}], "correct": ["a"]},
        {"text": "q", "options": [{"key": "a", "text": "x"}], "correct": ["a"]},
        {"text": "q", "options": [{"key": "a", "text": "x"}, {"key": "a", "text": "y"}], "correct": ["a"]},
        {"text": "q", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}], "correct": []},
        {"text": "q", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}], "correct": ["z"]},
    ]
    for b in bad:
        assert code_of(content.create_question, w.db, w.f, None, b) == "validation"


def test_uzbek_apostrophe_search(w):
    for apostrophe in ("o'zbek", "o‘zbek", "oʻzbek", "o’zbek"):
        content.create_question(w.db, w.f, w.cat, {"text": f"{apostrophe} tilida savol",
                                "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}], "correct": ["a"]})
    assert normalize_uz("O‘ZBEK") == "o'zbek"
    assert len(content.list_questions(w.db, "founder", w.f, q="O'ZBEK")) == 4
    assert len(content.list_questions(w.db, "founder", w.f, q="oʻzbek")) == 4
    assert content.list_questions(w.db, "founder", w.f, q="100%") == []          # LIKE belgilari xavfsiz


def test_import_is_all_or_nothing(w):
    good = {"text": "a?", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}], "correct": ["a"]}
    assert code_of(content.import_questions, w.db, w.f, [good, {"text": ""}]) == "import_failed"
    assert w.db.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0
    assert content.import_questions(w.db, w.f, [good, good], category_id=w.cat, publish=True)["imported"] == 2


def test_teacher_publish_requires_approval_unless_enabled(w):
    db = w.db
    q = content.create_question(db, w.t1, w.cat, {"text": "T?", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}],
                                                   "correct": ["b"]})["id"]
    assert code_of(content.set_question_status, db, w.t1, "teacher", q, "published") == "approval_required"
    content.set_question_status(db, w.t1, "teacher", q, "pending")
    assert notify.unread(db, w.f) >= 1                                           # Founder xabardor qilindi
    content.set_question_status(db, w.f, "founder", q, "published")
    assert code_of(content.update_question, db, w.t1, "teacher", q, None, None, 2) == "conflict"   # nashrdan keyin tahrir yo'q
    sysset.put(db, w.f, "teacher_can_publish", "1")
    q2 = content.create_question(db, w.t1, w.cat, {"text": "T2?", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}],
                                                    "correct": ["a"]})["id"]
    assert content.set_question_status(db, w.t1, "teacher", q2, "published")["status"] == "published"
    assert code_of(content.set_question_status, db, w.t1, "teacher", q2, "archived") == "forbidden"


def test_teacher_cannot_edit_foreign_question(w):
    q = w.questions(1, publish=False)[0]
    assert code_of(content.update_question, w.db, w.t1, "teacher", q, None, None, 2) == "forbidden"
    assert code_of(content.set_question_status, w.db, w.t1, "teacher", q, "pending") == "forbidden"


def test_test_publish_requires_published_questions(w):
    db = w.db
    qs = w.questions(3, publish=False)
    t = content.create_test(db, w.f, "Sinov", qs, is_public=True)["id"]
    assert code_of(content.set_test_status, db, w.f, "founder", t, "published") == "validation"
    for q in qs:
        content.set_question_status(db, w.f, "founder", q, "published")
    assert content.set_test_status(db, w.f, "founder", t, "published")["status"] == "published"
    empty = content.create_test(db, w.f, "Bo'sh", [])["id"]
    assert code_of(content.set_test_status, db, w.f, "founder", empty, "published") == "validation"


# =============================================================== imtihon engine

def test_exam_requires_verified_profile(w):
    w.questions(12)
    draft = w.profile(publish=False)
    assert code_of(exam.start_attempt, w.db, w.s1, "exam", profile_id=draft) == "not_found"   # EX-01


def test_exam_not_enough_questions(w):
    w.questions(5)
    p = w.profile(n=10)
    assert code_of(exam.start_attempt, w.db, w.s1, "exam", profile_id=p) == "not_enough_questions"
    assert w.db.execute("SELECT COUNT(*) FROM test_attempts").fetchone()[0] == 0     # yarim urinish qolmadi


def test_exam_full_flow_hides_answers_until_submit(w):
    db = w.db
    w.questions(30)
    p = w.profile(n=10, thr=8)
    r = exam.start_attempt(db, w.s1, "exam", profile_id=p)
    att = r["attempt_id"]
    view = exam.get_attempt(db, w.s1, att)
    assert view["total"] == 10 and view["remaining_seconds"] > 1400 and len(view["questions"]) == 10
    blob = json.dumps(view)
    assert '"correct"' not in blob and "explanation" not in blob and "is_correct" not in blob   # javob berilmaguncha kalit yashirin
    res = exam.answer(db, w.s1, att, view["questions"][0]["question_id"], ["a"])
    assert res["is_correct"] is True and res["correct"] == ["a"] and res["explanation"]          # javobdan keyin natija va izoh darhol
    answer_all(db, w.s1, att, correct=True, only=7)                              # jami 7 ta to'g'ri
    out = exam.submit(db, w.s1, att)
    assert out["score"] == 7 and out["passed"] is False and out["pass_score"] == 8 and out["unanswered"] == 3
    assert out["end_reason"] == "submitted" and len(out["review"]) == 10
    assert exam.submit(db, w.s1, att)["score"] == 7                              # ikki marta bosish xavfsiz
    assert code_of(exam.answer, db, w.s1, att, view["questions"][0]["question_id"], ["a"]) == "attempt_closed"


def test_exam_pass_boundary(w):
    db = w.db
    w.questions(30)
    p = w.profile(n=10, thr=8)
    att = exam.start_attempt(db, w.s1, "exam", profile_id=p)["attempt_id"]
    answer_all(db, w.s1, att, True, only=8)
    assert exam.submit(db, w.s1, att)["passed"] is True                           # aniq chegarada o'tadi


def test_one_attempt_in_progress_resumes(w):
    w.questions(30)
    p = w.profile()
    a = exam.start_attempt(w.db, w.s1, "exam", profile_id=p)
    b = exam.start_attempt(w.db, w.s1, "exam", profile_id=p)
    assert b["resumed"] is True and a["attempt_id"] == b["attempt_id"]
    c = exam.start_attempt(w.db, w.s1, "practice", count=5)                      # boshqa tur ham mavjudini davom ettiradi
    assert c["attempt_id"] == a["attempt_id"]


def test_time_expiry_server_side(w):
    db = w.db
    w.questions(30)
    att = exam.start_attempt(db, w.s1, "exam", profile_id=w.profile(n=10, thr=2))["attempt_id"]
    answer_all(db, w.s1, att, True, only=3)
    db.execute("UPDATE test_attempts SET deadline_at=? WHERE id=?", (past(1), att))     # vaqt o'tdi
    qid = db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=? AND order_number=4", (att,)).fetchone()[0]
    assert code_of(exam.answer, db, w.s1, att, qid, ["a"]) == "time_expired"
    r = exam.get_result(db, w.s1, att)
    assert r["end_reason"] == "time_expired" and r["score"] == 3 and r["unanswered"] == 7 and r["passed"] is True
    assert db.execute("SELECT COUNT(*) FROM attempt_answers WHERE attempt_id=?", (att,)).fetchone()[0] == 3   # kech javob yozilmadi


def test_expire_overdue_sweeper_and_lazy_view(w):
    db = w.db
    w.questions(30)
    att = exam.start_attempt(db, w.s1, "exam", profile_id=w.profile())["attempt_id"]
    db.execute("UPDATE test_attempts SET deadline_at=? WHERE id=?", (past(2), att))
    assert exam.expire_overdue(db) == 1
    assert exam.get_attempt(db, w.s1, att)["status"] == "scored"
    assert exam.expire_overdue(db) == 0
    assert exam.start_attempt(db, w.s1, "practice", count=5)["resumed"] is False   # yangi urinish ochiladi


def test_questions_frozen_in_attempt(w):
    db = w.db
    qs = w.questions(12)
    att = exam.start_attempt(db, w.s1, "exam", profile_id=w.profile(n=10, thr=5))["attempt_id"]
    frozen_ids = [r[0] for r in db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=?", (att,))]
    q = frozen_ids[0]
    content.update_question(db, w.f, "founder", q, {"text": "O'ZGARTIRILDI", "options": [{"key": "a", "text": "x"}, {"key": "b", "text": "y"}],
                                                    "correct": ["b"]})
    view = exam.get_attempt(db, w.s1, att)
    assert all(x["text"] != "O'ZGARTIRILDI" for x in view["questions"])
    exam.answer(db, w.s1, att, q, ["a"])                                          # eski kalit bo'yicha baholanadi
    assert db.execute("SELECT is_correct FROM attempt_answers WHERE attempt_id=? AND question_id=?", (att, q)).fetchone()[0] == 1


def test_answer_validation_and_ownership(w):
    db = w.db
    w.questions(30)
    att = exam.start_attempt(db, w.s1, "exam", profile_id=w.profile())["attempt_id"]
    qid = db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=? LIMIT 1", (att,)).fetchone()[0]
    assert code_of(exam.answer, db, w.s1, att, qid, ["zzz"]) == "validation"
    assert code_of(exam.answer, db, w.s1, att, 999999, ["a"]) == "not_found"
    assert code_of(exam.answer, db, w.s2, att, qid, ["a"]) == "not_found"          # boshqa o'quvchi
    assert code_of(exam.get_attempt, db, w.s2, att) == "not_found"
    assert code_of(exam.submit, db, w.s2, att) == "not_found"
    exam.answer(db, w.s1, att, qid, ["a"])
    assert code_of(exam.answer, db, w.s1, att, qid, ["b"]) == "already_answered"     # javobni o'zgartirib bo'lmaydi
    assert code_of(exam.answer, db, w.s1, att, qid, []) == "already_answered"        # olib tashlab ham bo'lmaydi


def test_practice_immediate_feedback_and_lock(w):
    db = w.db
    w.questions(10)
    att = exam.start_attempt(db, w.s1, "practice", count=5)["attempt_id"]
    view = exam.get_attempt(db, w.s1, att)
    assert view["feedback_policy"] == "immediate" and 370 <= view["remaining_seconds"] <= 375     # 5 savol x 75 soniya
    qid = view["questions"][0]["question_id"]
    res = exam.answer(db, w.s1, att, qid, ["b"])
    assert res["is_correct"] is False and res["correct"] == ["a"] and res["explanation"].startswith("Izoh")
    assert code_of(exam.answer, db, w.s1, att, qid, ["a"]) == "already_answered"
    assert exam.get_attempt(db, w.s1, att)["questions"][0]["is_correct"] is False


def test_mistakes_practice(w):
    db = w.db
    w.questions(10)
    assert code_of(exam.start_attempt, db, w.s1, "practice", count=5, mistakes_only=True) == "no_mistakes"
    att = exam.start_attempt(db, w.s1, "practice", count=5)["attempt_id"]
    answer_all(db, w.s1, att, correct=False)
    exam.submit(db, w.s1, att)
    st = exam.stats(db, w.s1)
    assert st["mistake_questions"] == 5 and st["attempts"] == 1
    att2 = exam.start_attempt(db, w.s1, "practice", count=5, mistakes_only=True)["attempt_id"]
    wrong = {r[0] for r in db.execute("SELECT question_id FROM attempt_answers WHERE attempt_id=?", (att,))}
    assert {r[0] for r in db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=?", (att2,))} == wrong


def test_per_category_quota(w):
    db = w.db
    w.questions(20)
    p = w.profile(n=6, thr=4, rules={"per_category": {str(w.cat): 4, str(w.cat2): 2}})
    att = exam.start_attempt(db, w.s1, "exam", profile_id=p)["attempt_id"]
    cats = [r[0] for r in db.execute("SELECT q.category_id FROM attempt_questions aq JOIN questions q ON q.id=aq.question_id WHERE aq.attempt_id=?", (att,))]
    assert cats.count(w.cat) == 4 and cats.count(w.cat2) == 2


def test_blocked_student_cannot_start(w):
    w.questions(30)
    founder.set_user_status(w.db, w.f, w.s1, "blocked")
    assert code_of(exam.start_attempt, w.db, w.s1, "practice", count=5) == "forbidden"


# =============================================================== topshiriqlar va ustoz doirasi

def make_assignment(w, who=None, role="founder", group=None, attempts=1, pct=60, start=-1, end=48, n=5):
    qs = w.questions(n)
    t = content.create_test(w.db, w.f, "Nazorat", qs, mode="exam")["id"]
    content.set_test_status(w.db, w.f, "founder", t, "published")
    fmt = lambda h: (datetime.now(timezone.utc) + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return content.assign_test(w.db, who or w.f, role, t, "group", group or w.g1, fmt(start), fmt(end), attempts, pct)["id"]


def test_teacher_assigns_only_to_own_group(w):
    qs = w.questions(5)
    t = content.create_test(w.db, w.f, "T", qs)["id"]
    content.set_test_status(w.db, w.f, "founder", t, "published")
    args = (w.db, w.t1, "teacher", t, "group", w.g2, "2026-12-01T09:00", "2026-12-02T09:00")
    assert code_of(content.assign_test, *args) == "forbidden"
    assert code_of(content.assign_test, w.db, w.t1, "teacher", t, "student", w.s3, "2026-12-01T09:00", "2026-12-02T09:00") == "forbidden"
    assert content.assign_test(w.db, w.t1, "teacher", t, "group", w.g1, "2026-12-01T09:00", "2026-12-02T09:00")["students_notified"] == 2
    assert code_of(content.assign_test, w.db, w.t1, "teacher", t, "group", w.g1, "2026-12-02T09:00", "2026-12-01T09:00") == "validation"


def test_assignment_flow_limits_and_window(w):
    db = w.db
    a = make_assignment(w, attempts=2, pct=60)
    assert code_of(exam.start_attempt, db, w.s3, "assignment", assignment_id=a) == "not_found"     # boshqa guruh
    att = exam.start_attempt(db, w.s1, "assignment", assignment_id=a)["attempt_id"]
    answer_all(db, w.s1, att, True, only=3)
    r = exam.submit(db, w.s1, att)
    assert r["pass_score"] == 3 and r["passed"] is True                                            # ceil(5*60/100)=3
    exam.submit(db, w.s1, exam.start_attempt(db, w.s1, "assignment", assignment_id=a)["attempt_id"])
    assert code_of(exam.start_attempt, db, w.s1, "assignment", assignment_id=a) == "attempts_exhausted"


def test_assignment_window_closed_and_upcoming(w):
    a1 = make_assignment(w, start=2, end=5)
    assert code_of(exam.start_attempt, w.db, w.s1, "assignment", assignment_id=a1) == "not_started"
    a2 = make_assignment(w, start=-5, end=-1)
    assert code_of(exam.start_attempt, w.db, w.s1, "assignment", assignment_id=a2) == "deadline_passed"
    states = {x["id"]: x["state"] for x in student.tests(w.db, w.s1)["assigned"]}
    assert states[a1] == "upcoming" and states[a2] == "closed"


def test_teacher_scope_on_students_and_results(w):
    db = w.db
    assert [g["id"] for g in teacher.my_groups(db, w.t1)] == [w.g1]
    assert {s["id"] for s in teacher.group_students(db, w.t1, w.g1)} == {w.s1, w.s2}
    assert code_of(teacher.group_students, db, w.t1, w.g2) == "forbidden"
    assert code_of(teacher.student_overview, db, w.t1, w.s3) == "forbidden"
    w.questions(10)
    att = exam.start_attempt(db, w.s1, "practice", count=5)["attempt_id"]
    exam.submit(db, w.s1, att)
    assert teacher.student_overview(db, w.t1, w.s1)["stats"]["attempts"] == 1
    assert len(teacher.group_results(db, w.t1, w.g1)) == 1
    assert teacher.attempt_review(db, w.t1, att)["total"] == 5
    assert code_of(teacher.attempt_review, db, w.t2, att) == "forbidden"
    assert code_of(teacher.group_results, db, w.t2, w.g1) == "forbidden"


def test_moved_student_leaves_old_teacher_scope(w):
    structure.move_student(w.db, w.f, w.s1, group_id=w.g2)
    assert code_of(teacher.student_overview, w.db, w.t1, w.s1) == "forbidden"
    assert teacher.student_overview(w.db, w.t2, w.s1)["student"]["first_name"] == "Ali"
    structure.unassign_teacher(w.db, w.f, w.g2, w.t2)
    assert code_of(teacher.student_overview, w.db, w.t2, w.s1) == "forbidden"


# =============================================================== davomat

def test_attendance_rules(w):
    db = w.db
    today = datetime.now(timezone(timedelta(hours=5))).date().isoformat()
    recs = [{"student_id": w.s1, "status": "present"}, {"student_id": w.s2, "status": "absent", "note": "kasal"}]
    assert teacher.mark_attendance(db, w.t1, "teacher", w.g1, today, recs)["changed"] == 2
    assert code_of(teacher.mark_attendance, db, w.t1, "teacher", w.g2, today, recs) == "forbidden"
    assert code_of(teacher.mark_attendance, db, w.t1, "teacher", w.g1, "2999-01-01", recs) == "validation"      # kelajak
    assert code_of(teacher.mark_attendance, db, w.t1, "teacher", w.g1, today, [{"student_id": w.s3, "status": "present"}]) == "validation"
    assert code_of(teacher.mark_attendance, db, w.t1, "teacher", w.g1, today, [{"student_id": w.s1, "status": "yo'q"}]) == "validation"
    assert teacher.mark_attendance(db, w.t1, "teacher", w.g1, today, recs)["changed"] == 0                      # o'zgarmagan
    assert teacher.mark_attendance(db, w.t1, "teacher", w.g1, today, [{"student_id": w.s2, "status": "excused"}])["changed"] == 1
    assert db.execute("SELECT COUNT(*) FROM audit_logs WHERE action='attendance.update'").fetchone()[0] == 1
    db.execute("UPDATE attendance SET marked_at=?", (past(48),))                                                # 48 soat oldin
    assert code_of(teacher.mark_attendance, db, w.t1, "teacher", w.g1, today, [{"student_id": w.s2, "status": "present"}]) == "edit_window_closed"
    assert teacher.mark_attendance(db, w.f, "founder", w.g1, today, [{"student_id": w.s2, "status": "present"}])["changed"] == 1
    a = student.attendance(db, w.s1)
    assert a["total"] == 1 and a["percent"] == 100


# =============================================================== darslar va o'quvchi paneli

def test_lessons_visible_only_when_assigned_and_published(w):
    db = w.db
    l = content.create_lesson(db, w.f, "Svetofor", "Matn")["id"]
    assert code_of(content.assign_lesson, db, w.f, "founder", l, [w.g1]) == "conflict"          # qoralama
    content.set_lesson_status(db, w.f, "founder", l, "published")
    assert code_of(content.assign_lesson, db, w.t1, "teacher", l, [w.g2]) == "forbidden"
    content.assign_lesson(db, w.t1, "teacher", l, [w.g1])
    assert [x["id"] for x in student.lessons(db, w.s1)] == [l] and student.lessons(db, w.s3) == []
    assert student.get_lesson(db, w.s1, l)["body"] == "Matn"
    assert code_of(student.get_lesson, db, w.s3, l) == "not_found"                              # biriktirilmagan
    student.complete_lesson(db, w.s1, l)
    student.complete_lesson(db, w.s1, l)                                                          # idempotent
    assert student.lessons(db, w.s1)[0]["done"] is True
    assert notify.unread(db, w.s1) >= 1 and notify.unread(db, w.s3) == 0


def test_dashboard_and_announcements(w):
    db = w.db
    finance.record_payment(db, w.f, w.e1["contract"]["id"], 500_000)
    assert notify.announce(db, w.f, "Bayram", "Dars bo'lmaydi", branch_id=w.branch)["recipients"] == 3
    assert notify.announce(db, w.f, "Chilonzor", "Xabar", branch_id=w.branch2)["recipients"] == 0
    d = student.dashboard(db, w.s1)
    assert d["debt_uzs"] == 1_500_000 and d["profile"]["enrollment"]["group_name"] == "B-01"
    assert d["profile"]["teachers"] == ["Bobur Karimov"] and d["unread_notifications"] == 1
    notify.mark_read(db, w.s1)
    assert notify.unread(db, w.s1) == 0


def test_founder_dashboard(w):
    w.questions(3)
    d = reports.dashboard(w.db)
    assert d["students"] == 3 and d["teachers"] == 2 and d["groups"] == 2 and d["published_questions"] == 3


def test_settings_validation(w):
    assert code_of(sysset.put, w.db, w.f, "teacher_can_publish", "2") == "validation"
    assert code_of(sysset.put, w.db, w.f, "nomalum", "1") == "validation"
    assert sysset.put(w.db, w.f, "attendance_edit_hours", "48")["attendance_edit_hours"] == "48"
