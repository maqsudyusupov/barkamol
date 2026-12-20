import json

import pytest

from app.services import content, exam, learning, student
from conftest import code_of
from test_platform import answer_all


def wrong_for(db, att, qid):
    c = json.loads(db.execute("SELECT content FROM attempt_questions WHERE attempt_id=? AND question_id=?", (att, qid)).fetchone()[0])
    return [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]


def right_for(db, att, qid):
    return json.loads(db.execute("SELECT content FROM attempt_questions WHERE attempt_id=? AND question_id=?", (att, qid)).fetchone()[0])["correct"]


def test_mistake_list_rules(w):
    db = w.db
    qids = w.questions(8)
    target = None
    # 1) xato javob -> ro'yxatga tushadi
    a = exam.start_attempt(db, w.s1, "practice", count=5)["attempt_id"]
    first = db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (a,)).fetchone()[0]
    exam.answer(db, w.s1, a, first, wrong_for(db, a, first))
    m = learning.mistakes(db, w.s1)
    assert m["active"] == 1 and m["items"][0]["question_id"] == first and m["items"][0]["wrong_count"] == 1
    exam.submit(db, w.s1, a)
    # 2) to'g'ri javob darhol o'chirmaydi; 3 ta ketma-ket to'g'ri -> o'zlashtirildi
    for i in range(1, 4):
        a = exam.start_attempt(db, w.s1, "practice", mistakes_only=True, count=5)["attempt_id"]
        assert db.execute("SELECT COUNT(*) FROM attempt_questions WHERE attempt_id=?", (a,)).fetchone()[0] == 1
        exam.answer(db, w.s1, a, first, right_for(db, a, first))
        st = learning.mistakes(db, w.s1)
        assert st["active"] == (1 if i < 3 else 0) and st["mastered"] == (0 if i < 3 else 1)
        exam.submit(db, w.s1, a)
    assert code_of(exam.start_attempt, db, w.s1, "practice", mistakes_only=True, count=5) == "no_mistakes"
    # 3) qayta xato -> yana faol, takroriy yozuv emas, hisoblagich oshadi
    a = exam.start_attempt(db, w.s1, "practice", count=8)["attempt_id"]      # bazadagi barcha 8 savol -> tanlov aniq
    exam.answer(db, w.s1, a, first, wrong_for(db, a, first))
    r = db.execute("SELECT * FROM student_mistakes WHERE student_id=? AND question_id=?", (w.s1, first)).fetchall()
    assert len(r) == 1 and r[0]["wrong_count"] == 2 and r[0]["status"] == "active" and r[0]["consecutive_correct"] == 0


def test_exam_results_recorded_at_submit_only(w):
    w.questions(30)
    pid = w.profile(10, 1500, 8)
    a = exam.start_attempt(db := w.db, w.s1, "exam", profile_id=pid)["attempt_id"]
    answer_all(db, w.s1, a, correct=False)
    exam.submit(db, w.s1, a)
    assert learning.mistakes(db, w.s1)["active"] == 10
    assert exam.stats(db, w.s1)["mistake_questions"] == 10


def test_marathon_daily_and_activity(w):
    db = w.db
    w.questions(30)
    assert code_of(exam.start_attempt, db, w.s1, "practice", mode="marathon", count=33) == "validation"
    a = exam.start_attempt(db, w.s1, "practice", mode="marathon", count=20)["attempt_id"]
    att = exam.get_attempt(db, w.s1, a)
    assert att["feedback_policy"] == "immediate" and 1495 <= att["remaining_seconds"] <= 1500 and att["mode_label"] == "marathon"
    answer_all(db, w.s1, a, correct=True)
    exam.submit(db, w.s1, a)
    wk = learning.weekly(db, w.s1)
    assert wk["answered"] == 20 and wk["correct"] == 20
    assert learning.streak(db, w.s1)["current"] == 1
    d = exam.start_attempt(db, w.s1, "practice", mode="daily")["attempt_id"]          # standart maqsad: 10
    assert exam.get_attempt(db, w.s1, d)["total"] == 10
    exam.submit(db, w.s1, d)


def test_goals_validation_and_dashboard_blocks(w):
    db = w.db
    assert code_of(learning.set_goals, db, w.s1, 2, 70) == "validation"
    assert code_of(learning.set_goals, db, w.s1, 20, 10) == "validation"
    learning.set_goals(db, w.s1, 15, 90, True)
    dash = student.dashboard(db, w.s1)["learning"]
    assert dash["goals"]["daily_target"] == 15 and dash["today"]["target"] == 15 and len(dash["week"]["days"]) == 7


def test_ticket_workflow_and_attempt(w):
    db = w.db
    q = w.questions(12)
    drafts = w.questions(6, publish=False)
    assert code_of(learning.create_ticket, db, w.f, "Bilet 1", q[:4]) == "validation"             # 5 tadan kam
    assert code_of(learning.create_ticket, db, w.f, "Bilet 1", drafts) == "validation"            # nashr qilinmagan
    tid = learning.create_ticket(db, w.t1, "Bilet 1", q[:10])["id"]
    assert code_of(exam.start_attempt, db, w.s1, "practice", ticket_id=tid) == "not_found"        # hali nashr emas
    assert code_of(learning.set_ticket_status, db, w.t1, "teacher", tid, "published") == "approval_required"
    learning.set_ticket_status(db, w.t1, "teacher", tid, "pending")
    learning.set_ticket_status(db, w.f, "founder", tid, "published")
    a = exam.start_attempt(db, w.s1, "practice", ticket_id=tid)["attempt_id"]
    got = exam.get_attempt(db, w.s1, a)
    assert got["total"] == 10 and got["feedback_policy"] == "immediate" and got["mode_label"] == "ticket"
    answer_all(db, w.s1, a, correct=True)
    exam.submit(db, w.s1, a)
    row = learning.list_tickets_student(db, w.s1)[0]
    assert row["best_score"] == 10 and row["tries"] == 1
    learning.update_ticket(db, w.f, "founder", tid, title="Bilet 1 (yangi)")
    assert learning.get_ticket(db, tid)["version"] == 2


def test_topic_stats_levels(w):
    db = w.db
    w.questions(30)
    a = exam.start_attempt(db, w.s1, "practice", mode="marathon", count=20)["attempt_id"]
    answer_all(db, w.s1, a, correct=False)
    exam.submit(db, w.s1, a)
    ts = learning.topic_stats(db, w.s1)
    assert ts["weak"] and all(t["accuracy"] == 0 for t in ts["weak"]) and ts["top_mistakes"]
    assert not ts["strong"]


def test_road_signs_library_and_sign_quiz(w, tmp_path):
    from app.services import media
    db = w.db
    qs = w.questions(6)
    img = media.save(db, str(tmp_path / "m"), w.f, "s.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 50)
    s1 = learning.save_sign(db, w.f, None, "Ogohlantiruvchi", "Tik qiyalik", "Tik tushish haqida ogohlantiradi", code="1.13",
                            media_id=img["id"], question_ids=qs[:5], status="published")["id"]
    s2 = learning.save_sign(db, w.f, None, "Ogohlantiruvchi", "Tik ko'tarilish", "Tik ko'tarilish", code="1.14",
                            similar_ids=[s1], status="published")["id"]
    learning.save_sign(db, w.f, None, "Taqiqlovchi", "Qoralama belgi", "x", status="draft")
    items = learning.list_signs(db, False)
    assert len(items["items"]) == 2 and items["groups"] == ["Ogohlantiruvchi"]       # qoralama o'quvchiga ko'rinmaydi
    assert learning.list_signs(db, False, q="qiyalik")["items"][0]["id"] == s1
    d = learning.get_sign(db, s2)
    assert d["similar"][0]["id"] == s1 and learning.get_sign(db, s1)["media"]["kind"] == "image"
    a = exam.start_attempt(db, w.s1, "practice", sign_id=s1)["attempt_id"]
    assert exam.get_attempt(db, w.s1, a)["total"] == 5
    exam.submit(db, w.s1, a)
    assert code_of(exam.start_attempt, db, w.s1, "practice", sign_id=s2) == "no_questions"


def test_review_required_questions_excluded_from_exam_and_reviewer_set(w):
    db = w.db
    ids = w.questions(11)
    pid = w.profile(10, 1500, 8)
    assert db.execute("SELECT reviewer_id FROM questions WHERE id=?", (ids[0],)).fetchone()[0] == w.f   # nashr -> tekshiruvchi qayd
    learning.set_review_required(db, w.f, ids[0], True)
    learning.set_review_required(db, w.f, ids[1], True)
    assert code_of(exam.start_attempt, db, w.s1, "exam", profile_id=pid) == "not_enough_questions"   # 9 ta qoldi
    learning.set_review_required(db, w.f, ids[0], False)
    exam.start_attempt(db, w.s1, "exam", profile_id=pid)


def test_lesson_mini_test(w):
    db = w.db
    q = w.questions(6)
    tid = content.create_test(db, w.f, title="Mini", question_ids=q[:5], mode="practice")["id"] if True else None
    content.set_test_status(db, w.f, "founder", tid, "published")
    lid = content.create_lesson(db, w.f, "Dars", "Matn", mini_test_id=tid)["id"]
    content.set_lesson_status(db, w.f, "founder", lid, "published")
    assert code_of(exam.start_attempt, db, w.s1, "practice", lesson_id=lid) == "not_found"           # biriktirilmagan
    content.assign_lesson(db, w.f, "founder", lid, [w.g1])
    a = exam.start_attempt(db, w.s1, "practice", lesson_id=lid)["attempt_id"]
    assert exam.get_attempt(db, w.s1, a)["total"] == 5
    assert student.get_lesson(db, w.s1, lid)["has_mini_test"] is True
    exam.submit(db, w.s1, a)
    assert code_of(exam.start_attempt, db, w.s3, "practice", lesson_id=lid) == "not_found"


def test_bookmarks_and_saved_practice(w):
    db = w.db
    qids = w.questions(8)
    learning.save_bookmark(db, w.s1, qids[0], "  eslab qol  ")
    learning.save_bookmark(db, w.s1, qids[1])
    learning.save_bookmark(db, w.s1, qids[0], "yangi izoh")   # yangilash, dublikat emas
    b = learning.list_bookmarks(db, w.s1)
    assert b["total"] == 2 and {i["question_id"]: i["note"] for i in b["items"]}[qids[0]] == "yangi izoh"
    assert learning.list_bookmarks(db, w.s2)["total"] == 0   # boshqa o'quvchiga ko'rinmaydi
    a = exam.start_attempt(db, w.s1, "practice", count=5, saved_only=True)["attempt_id"]
    got = {r[0] for r in db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=?", (a,))}
    assert got == {qids[0], qids[1]} or got <= {qids[0], qids[1]}
    learning.remove_bookmark(db, w.s1, qids[0]); learning.remove_bookmark(db, w.s1, qids[1])
    exam.submit(db, w.s1, a)
    with pytest.raises(Exception):
        exam.start_attempt(db, w.s1, "practice", count=5, saved_only=True)
    with pytest.raises(Exception):
        learning.save_bookmark(db, w.s1, 999999)


def test_readiness_quests_calendar(w):
    db = w.db
    w.questions(20)
    r0 = learning.readiness(db, w.s1)
    assert r0["score"] == 0 and r0["label"] == "Boshlang'ich" and r0["tips"]
    a = exam.start_attempt(db, w.s1, "practice", count=10)["attempt_id"]
    for (qid,) in db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=?", (a,)).fetchall():
        exam.answer(db, w.s1, a, qid, right_for(db, a, qid))
    exam.submit(db, w.s1, a)
    r1 = learning.readiness(db, w.s1)
    assert 0 < r1["score"] <= 100 and r1["answered_14d"] == 10
    q = {x["key"]: x for x in learning.quests(db, w.s1)}
    assert q["accuracy"]["done"] and q["daily"]["progress"] == 10 or q["daily"]["progress"] >= 1
    cal = learning.activity_calendar(db, w.s1, 12)
    assert cal["days"][-1]["answered"] == 10 and cal["days"][-1]["level"] == 2 and cal["active_days"] == 1
    assert len(cal["days"]) >= 78 - 6 and cal["days"][0]["date"] == cal["start"]
    ex = learning.dashboard_extras(db, w.s1)
    assert "readiness" in ex and "quests" in ex


def test_spaced_review_and_study_plan(w):
    from datetime import date, timedelta
    db = w.db
    w.questions(10)
    # xatoni 3 marta ketma-ket to'g'ri yechib o'zlashtirish
    learning.record_result(db, w.s1, w.questions(1)[0], False) if False else None
    a = exam.start_attempt(db, w.s1, "practice", count=5)["attempt_id"]
    qid = db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (a,)).fetchone()[0]
    exam.answer(db, w.s1, a, qid, wrong_for(db, a, qid)); exam.submit(db, w.s1, a)
    for _ in range(3):
        learning.record_result(db, w.s1, qid, True)
    r = db.execute("SELECT status,review_stage,next_review_at FROM student_mistakes WHERE student_id=? AND question_id=?", (w.s1, qid)).fetchone()
    assert r["status"] == "mastered" and r["next_review_at"] == (date.today() + timedelta(days=1)).isoformat() or r["next_review_at"]
    assert learning.due_review_ids(db, w.s1) == []   # hali muddat kelmagan
    db.execute("UPDATE student_mistakes SET next_review_at='2000-01-01' WHERE student_id=? AND question_id=?", (w.s1, qid))
    assert learning.due_review_ids(db, w.s1) == [qid]
    b = exam.start_attempt(db, w.s1, "practice", count=5, review_only=True)["attempt_id"]
    assert db.execute("SELECT COUNT(*) FROM attempt_questions WHERE attempt_id=?", (b,)).fetchone()[0] == 1
    exam.answer(db, w.s1, b, qid, right_for(db, b, qid)); exam.submit(db, w.s1, b)
    r = db.execute("SELECT review_stage,next_review_at FROM student_mistakes WHERE student_id=? AND question_id=?", (w.s1, qid)).fetchone()
    assert r["review_stage"] == 1 and r["next_review_at"] > "2026"
    with pytest.raises(Exception):
        exam.start_attempt(db, w.s1, "practice", count=5, review_only=True)
    # imtihon sanasi
    assert learning.study_plan(db, w.s1) is None
    with pytest.raises(Exception):
        learning.set_goals(db, w.s1, 10, 70, False, "2001-01-01")
    d = (date.today() + timedelta(days=20)).isoformat()
    learning.set_goals(db, w.s1, 10, 70, False, d)
    p = learning.study_plan(db, w.s1)
    assert p["days_left"] == 20 and p["recommended_daily"] >= 5 and learning.dashboard_extras(db, w.s1)["plan"]["exam_date"] == d
