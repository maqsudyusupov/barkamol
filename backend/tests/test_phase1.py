"""Faza 1 (v2.11): migratsiyalar, U-01/02/03, B-01/04, O-03/04/05/08, T-19, B-08."""
import json
from datetime import datetime, timedelta

import pytest

from app import migrations
from app.config import Settings
from app.services import content, exam, flashcards, founder, insights, learning, notify, qreports, reminders, reports, settings as sysset, telegram
from conftest import CFG, code_of
from test_learning import wrong_for
from test_platform import answer_all


# ---------------------------------------------------------------- T-12
def test_t12_migrations_recorded_and_idempotent(db):
    v = migrations.current_version(db)
    assert v == max(m[0] for m in migrations.MIGRATIONS)
    assert migrations.run(db) == []
    names = {r[0] for r in db.execute("SELECT name FROM schema_version")}
    assert {"baseline_2_10", "teacher_notes", "question_reports", "state_exams", "reminder_log", "sign_cards", "notification_kind"} <= names


def test_t12_failed_migration_rolls_back(db, monkeypatch):
    monkeypatch.setattr(migrations, "MIGRATIONS", [*migrations.MIGRATIONS, (99, "broken", "CREATE TABLE ok_t(x INTEGER); INSERT INTO nope VALUES (1)")])
    with pytest.raises(Exception):
        migrations.run(db)
    assert db.execute("SELECT 1 FROM sqlite_master WHERE name='ok_t'").fetchone() is None     # qisman o'zgarish qolmadi
    assert migrations.current_version(db) < 99


# ---------------------------------------------------------------- T-19
def test_t19_sim_rules_from_settings(w):
    assert exam.sim_rules(w.db) == (20, 1500, 90)
    sysset.put(w.db, w.f, "sim_question_count", 10)
    sysset.put(w.db, w.f, "sim_pass_percent", 80)
    assert exam.sim_rules(w.db) == (10, 1500, 80) and exam.default_pass(10, w.db) == 8
    assert code_of(sysset.put, w.db, w.f, "sim_pass_percent", 10) == "validation"
    assert code_of(sysset.put, w.db, w.f, "sim_question_count", "x") == "validation"
    w.questions(30)
    a = exam.start_attempt(w.db, w.s1, "practice", mode="simulator")
    assert w.db.execute("SELECT COUNT(*) FROM attempt_questions WHERE attempt_id=?", (a["attempt_id"],)).fetchone()[0] == 10


def _aged(w):
    """enroll_student kurs boshlanish sanasini bugunga qo'yadi: «yangi o'quvchi» istisnosini chetlab o'tish uchun oldinga suramiz."""
    w.db.execute("UPDATE students SET course_start_date='2026-11-01'")


# ---------------------------------------------------------------- U-01 / U-02 / U-03
def test_u01_at_risk(w):
    _aged(w)
    w.questions(30)
    res = insights.at_risk_for_teacher(w.db, w.t1)
    ids = {x["id"]: x for x in res["items"]}
    assert w.s1 in ids and w.s2 in ids and w.s3 not in ids            # s3 boshqa ustoz guruhida
    assert "Hali hech narsa yechmagan" in ids[w.s1]["reasons"][0] and ids[w.s1]["level"] == "high"
    a = exam.start_attempt(w.db, w.s1, "practice", count=10)["attempt_id"]
    answer_all(w.db, w.s1, a, correct=True)
    assert w.s1 not in {x["id"] for x in insights.at_risk_for_teacher(w.db, w.t1)["items"]}      # faol bo'ldi
    # davomat: 2 hafta ichida 2 marta kelmagan
    from app.services import teacher as tsvc
    for d in range(2):
        day = (datetime.now() - timedelta(days=d + 1)).date().isoformat()
        tsvc.mark_attendance(w.db, w.f, "founder", w.g1, day, [{"student_id": w.s1, "status": "absent"}])
    r = {x["id"]: x for x in insights.at_risk_for_teacher(w.db, w.t1)["items"]}[w.s1]
    assert any("darsga kelmagan" in t for t in r["reasons"])


def test_u02_heatmap_scope(w):
    w.questions(20)
    a = exam.start_attempt(w.db, w.s1, "practice", count=10)["attempt_id"]
    answer_all(w.db, w.s1, a, correct=True)
    hm = insights.heatmap(w.db, w.g1)
    assert {s["id"] for s in hm["students"]} == {w.s1, w.s2} and hm["topics"]
    row = next(s for s in hm["students"] if s["id"] == w.s1)
    assert any(c and c["n"] > 0 for c in row["cells"])
    assert all(c is None for c in next(s for s in hm["students"] if s["id"] == w.s2)["cells"])
    from app.services.teacher_scope import ensure_teacher_group
    assert code_of(ensure_teacher_group, w.db, w.t2, w.g1) == "forbidden"


def test_u03_notes_private_to_author_and_scoped(w):
    n = insights.add_note(w.db, w.t1, w.s1, "  Dushanba kuni qo'ng'iroq qilish  ", pinned=True)["id"]
    assert insights.list_notes(w.db, w.s1)[0]["body"] == "Dushanba kuni qo'ng'iroq qilish"
    assert code_of(insights.add_note, w.db, w.t2, w.s1, "x") == "forbidden"          # boshqa guruh ustozi
    assert code_of(insights.update_note, w.db, w.t2, n, "hack", None) == "forbidden"
    assert code_of(insights.delete_note, w.db, w.t2, n) == "forbidden"
    assert code_of(insights.add_note, w.db, w.t1, w.s1, "   ") == "validation"
    insights.update_note(w.db, w.t1, n, "Yangilandi", False)
    assert insights.list_notes(w.db, w.s1)[0]["pinned"] == 0
    insights.delete_note(w.db, w.t1, n)
    assert insights.list_notes(w.db, w.s1) == []


# ---------------------------------------------------------------- B-04 / B-01
def test_b04_state_exams_and_stats(w):
    insights.record_state_exam(w.db, w.f, w.s1, "2026-12-01", "theory", "failed")
    r = insights.record_state_exam(w.db, w.f, w.s1, "2026-12-08", "theory", "passed", score=19)
    assert r["attempt_no"] == 2
    insights.record_state_exam(w.db, w.f, w.s2, "2026-12-08", "theory", "passed")
    insights.record_state_exam(w.db, w.f, w.s3, "2026-12-09", "theory", "absent")
    st = insights.state_exam_stats(w.db)
    assert st["passed"] == 2 and st["failed"] == 1 and st["absent"] == 1 and st["pass_rate"] == 67
    assert st["first_try_rate"] == 50                                   # s1 yiqilgan, s2 o'tgan
    assert any(g["group"] == "B-01" and g["rate"] == 67 for g in st["by_group"])
    assert any(t["teacher"].startswith("Bobur") for t in st["by_teacher"])
    assert code_of(insights.record_state_exam, w.db, w.f, w.s1, "2999-01-01", "theory", "passed") == "validation"
    assert code_of(insights.record_state_exam, w.db, w.f, w.s1, "2026-12-01", "theory", "maybe") == "validation"
    assert code_of(insights.record_state_exam, w.db, w.f, 99999, "2026-12-01", "theory", "passed") == "not_found"
    insights.delete_state_exam(w.db, w.f, insights.list_state_exams(w.db)[0]["id"])


def test_b01_founder_overview(w):
    _aged(w)
    w.questions(5, publish=False)
    for q in w.db.execute("SELECT id FROM questions").fetchall():
        w.db.execute("UPDATE questions SET status='pending' WHERE id=?", (q[0],))
    ov = insights.founder_overview(w.db)
    kinds = {a["kind"] for a in ov["attention"]}
    assert "approvals" in kinds and "risk" in kinds
    assert len(ov["trend"]["months"]) == 6 and all(len(v) == 6 for k, v in ov["trend"].items() if k != "months")
    assert {b["name"] for b in ov["branches"]} == {"Markaziy filial", "Chilonzor filiali"}
    assert next(b for b in ov["branches"] if b["name"] == "Markaziy filial")["students"] == 3


# ---------------------------------------------------------------- O-03
def test_o03_option_notes_and_explain_mistake(w):
    cat = w.cat
    q = content.create_question(w.db, w.f, cat, {"text": "Savol?", "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}, {"key": "c", "text": "C"}],
                                                 "correct": ["a"], "explanation": "Umumiy izoh",
                                                 "option_notes": {"b": "B nega noto'g'ri", "zzz": "begona kalit", "c": "  "}})["id"]
    content.set_question_status(w.db, w.f, "founder", q, "published")
    saved = json.loads(w.db.execute("SELECT content FROM questions WHERE id=?", (q,)).fetchone()[0])
    assert saved["option_notes"] == {"b": "B nega noto'g'ri"}              # begona kalit va bo'sh izoh tashlandi
    assert code_of(learning.explain_mistake, w.db, w.s1, q) == "not_found"  # hali xato qilinmagan
    a = exam.start_attempt(w.db, w.s1, "practice", count=5)["attempt_id"]
    res = exam.answer(w.db, w.s1, a, q, ["b"])
    assert res["option_notes"] == {"b": "B nega noto'g'ri"}
    ex = learning.explain_mistake(w.db, w.s1, q)
    assert ex["correct"] == ["a"] and ex["option_notes"]["b"] and ex["explanation"] == "Umumiy izoh"
    assert code_of(learning.explain_mistake, w.db, w.s2, q) == "not_found"   # boshqa o'quvchining xatosi emas
    w.db.execute("INSERT INTO lessons(category,title,body,status,created_at,updated_at) VALUES (?,?,?,?,?,?)", ("Yo'l belgilari", "Belgilar darsi", "[]", "published", "x", "x"))
    assert learning.explain_mistake(w.db, w.s1, q)["lessons"][0]["title"] == "Belgilar darsi"


# ---------------------------------------------------------------- O-05
def test_o05_question_reports_flow(w):
    ids = w.questions(6)
    q = ids[0]
    r = qreports.report(w.db, w.s1, q, "wrong_answer", "  javob xato  ")
    assert not r["auto_flagged"]
    assert code_of(qreports.report, w.db, w.s1, q, "typo", None) == "conflict"       # bir savolga bitta ochiq xabar
    assert code_of(qreports.report, w.db, w.s2, q, "nope", None) == "validation"
    qreports.report(w.db, w.s2, q, "unclear", None)
    assert qreports.report(w.db, w.s3, q, "image", None)["auto_flagged"] is True      # 3 ta turli o'quvchi -> tekshiruvga
    assert w.db.execute("SELECT review_required FROM questions WHERE id=?", (q,)).fetchone()[0] == 1
    lst = qreports.list_reports(w.db)
    assert lst["open_total"] == 3 and lst["items"][0]["open_count"] == 3
    rid = lst["items"][0]["id"]
    assert qreports.handle(w.db, w.f, rid, "resolved", "Tuzatildi")["closed"] == 3
    assert qreports.list_reports(w.db)["open_total"] == 0
    assert notify.unread(w.db, w.s1) == 1
    qreports.report(w.db, w.s1, q, "typo", None)                                      # yopilgandan keyin yangidan mumkin
    assert code_of(qreports.report, w.db, w.s1, 99999, "typo", None) == "not_found"
    assert code_of(qreports.handle, w.db, w.f, rid, "burn", None) == "validation"


# ---------------------------------------------------------------- O-04
def _signs(w, n=6):
    ids = []
    for i in range(n):
        ids.append(learning.save_sign(w.db, w.f, None, "Ogohlantiruvchi" if i < 4 else "Taqiqlovchi", f"Belgi {i}", f"Ma'no {i}", code=f"1.{i}", status="published")["id"])
    return ids


def test_o04_sign_flashcards_and_quiz(w):
    ids = _signs(w)
    d = flashcards.deck(w.db, w.s1)
    assert d["new"] == 6 and d["due"] == 0 and len(d["cards"]) == 6
    assert flashcards.rate(w.db, w.s1, ids[0], True)["box"] == 1
    assert flashcards.rate(w.db, w.s1, ids[0], True)["box"] == 2
    assert flashcards.rate(w.db, w.s1, ids[0], False)["box"] == 0                    # bilmasa 0-qutiga qaytadi
    d = flashcards.deck(w.db, w.s1)
    assert d["new"] == 5 and d["due"] == 1                                           # 0-quti: darhol qayta ko'rsatiladi
    assert code_of(flashcards.rate, w.db, w.s1, 99999, True) == "not_found"
    qz = flashcards.quiz(w.db, 5)
    assert len(qz["items"]) == 5 and all(len(i["options"]) == 4 and any(o["id"] == i["sign_id"] for o in i["options"]) for i in qz["items"])
    assert "answer" not in json.dumps(qz) and "meaning" not in json.dumps(qz)        # javob oldindan oshkor bo'lmaydi
    it = qz["items"][0]
    wrong = next(o["id"] for o in it["options"] if o["id"] != it["sign_id"])
    assert flashcards.check(w.db, it["sign_id"], it["sign_id"])["correct"] is True
    assert flashcards.check(w.db, it["sign_id"], wrong)["correct"] is False
    assert w.db.execute("SELECT COUNT(*) FROM xp_events").fetchone()[0] == 0          # XP yo'q


def test_o04_quiz_needs_four_signs(w):
    _signs(w, 3)
    assert code_of(flashcards.quiz, w.db, 5) == "not_enough"


# ---------------------------------------------------------------- O-08
class _Cfg(Settings):
    pass


def test_o08_reminders(w, monkeypatch):
    sent = []
    monkeypatch.setattr(telegram, "send_message", lambda cfg, chat, text: sent.append((chat, text)) or True)
    cfg = Settings(telegram_token="T", telegram_bot_username="b")
    for uid, chat in ((w.s1, "111"), (w.s2, "222")):
        w.db.execute("INSERT INTO telegram_links(user_id,chat_id,reminders,linked_at) VALUES (?,?,1,'x')", (uid, chat))
    w.db.execute("UPDATE telegram_links SET reminders=0 WHERE user_id=?", (w.s2,))     # s2 o'chirgan
    now = datetime(2026, 12, 21, 8, 20, tzinfo=reminders.TZ)                              # dushanba 08:20 (dars 09:15 da: 55 daqiqa oldin)
    reminders.set_schedule(w.db, w.f, w.g1, [{"weekday": 0, "start_time": "09:15", "note": "Nazariya"}])
    assert reminders.run(w.db, cfg, now)["lesson"] == 1
    assert sent and sent[0][0] == "111" and "09:15" in sent[0][1]
    assert reminders.run(w.db, cfg, now)["lesson"] == 0                                   # bir marta
    assert reminders.run(w.db, cfg, now.replace(hour=7))["lesson"] == 0                    # hali erta (2 soat oldin)
    # ustoz xabari Telegram'ga ham boradi
    notify.message_group(w.db, w.t1, w.g1, "Ertaga dars", "Soat 9 da")
    assert reminders.run(w.db, cfg, now)["message"] == 1 and any("Ertaga dars" in t for _, t in sent)
    # kunlik maqsad: kechqurun, faqat eslatma yoqilgan va bugun faol bo'lmaganlarga
    learning.set_goals(w.db, w.s1, 20, 100, reminder_enabled=True)
    ev = now.replace(hour=20)
    assert reminders.run(w.db, cfg, ev)["goal"] == 1
    # global o'chirgich va bot yo'q holat
    sysset.put(w.db, w.f, "reminders_enabled", 0)
    assert sum(reminders.run(w.db, cfg, ev.replace(day=22)).values()) == 0
    assert sum(reminders.run(w.db, Settings(), now).values()) == 0


def test_o08_schedule_validation(w):
    assert code_of(reminders.set_schedule, w.db, w.f, w.g1, [{"weekday": 9, "start_time": "09:00"}]) == "validation"
    assert code_of(reminders.set_schedule, w.db, w.f, w.g1, [{"weekday": 1, "start_time": "25:00"}]) == "validation"
    assert code_of(reminders.set_schedule, w.db, w.f, 99999, []) == "not_found"
    assert len(reminders.set_schedule(w.db, w.f, w.g1, [{"weekday": 1, "start_time": "10:00"}, {"weekday": 3, "start_time": "10:00"}])) == 2


# ---------------------------------------------------------------- B-08
def test_b08_audit_filters_and_csv(w):
    founder.create_branch(w.db, w.f, "Yangi filial")
    sysset.put(w.db, w.f, "attendance_edit_hours", 12)
    all_rows = founder.list_audit(w.db, 50, 0)
    assert all_rows and "actor" in all_rows[0]
    only = founder.list_audit(w.db, 50, 0, action="settings")
    assert only and all(r["action"].startswith("settings") for r in only)
    assert founder.list_audit(w.db, 50, 0, entity_type="branch")
    assert founder.list_audit(w.db, 50, 0, actor_id=w.f) and not founder.list_audit(w.db, 50, 0, actor_id=99999)
    assert founder.list_audit(w.db, 50, 0, q="attendance_edit_hours")
    assert not founder.list_audit(w.db, 50, 0, action="%")                      # LIKE belgilari qochiriladi
    csv = reports.audit_csv(w.db, action="settings")
    assert csv.splitlines()[0].startswith("id,") and "settings.change" in csv
    assert "settings" in founder.audit_facets(w.db)["actions"]
