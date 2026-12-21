"""Ustoz: guruh xatolarini ko'rish, o'quvchilar bilan birga mashq (saqlanmaydi), o'quvchining jami test vaqti, data papkasi."""
import json
import os

import pytest

from app.errors import ServiceError
from app.services import exam, teacher, teacher_practice as tp, timespent
from conftest import code_of
from test_social import take


@pytest.fixture()
def tw(w):
    w.questions(30)
    return w


def wrong_attempt(w, sid, n=5):
    return take(w, sid, n, right=0)


def test_group_question_view_shows_answer_and_who_failed(tw):
    wrong_attempt(tw, tw.s1, 25); wrong_attempt(tw, tw.s2, 25)          # 30 tadan 25 ta: ikkalasida umumiy xato savollar albatta bor
    top = teacher.group_mistakes(tw.db, tw.t1, tw.g1)["top_questions"]
    assert top and top[0]["students"] == 2
    v = tp.question_view(tw.db, tw.t1, tw.g1, top[0]["question_id"])
    assert v["correct"] == ["a"] and v["explanation"].startswith("Izoh")
    assert {s["id"] for s in v["students"]} == {tw.s1, tw.s2} and all(s["wrong_count"] >= 1 for s in v["students"])


def test_teacher_cannot_view_other_groups(tw):
    wrong_attempt(tw, tw.s3)
    qid = tw.db.execute("SELECT question_id FROM student_mistakes WHERE student_id=? LIMIT 1", (tw.s3,)).fetchone()[0]
    assert code_of(tp.question_view, tw.db, tw.t1, tw.g2, qid) == "forbidden"
    assert code_of(tp.start, tw.db, tw.t1, "group_mistakes", tw.g2, None, None, None, 5) == "forbidden"
    assert code_of(tp.start, tw.db, tw.t1, "student_mistakes", None, tw.s3, None, None, 5) == "forbidden"


def test_practice_sources_and_check(tw):
    wrong_attempt(tw, tw.s1)
    for src, kw in (("group_mistakes", dict(group_id=tw.g1)), ("student_mistakes", dict(student_id=tw.s1)), ("bank", {})):
        r = tp.start(tw.db, tw.t1, src, kw.get("group_id"), kw.get("student_id"), None, None, 4)
        assert 1 <= r["total"] <= 4
        assert all("correct" not in q and "explanation" not in q for q in r["questions"])      # javob oldindan berilmaydi
    q = r["questions"][0]
    assert tp.check(tw.db, q["question_id"], ["a"])["is_correct"] is True
    bad = tp.check(tw.db, q["question_id"], ["b"])
    assert bad["is_correct"] is False and bad["correct"] == ["a"]
    assert code_of(tp.check, tw.db, q["question_id"], ["zzz"]) == "validation"
    assert code_of(tp.start, tw.db, tw.t1, "xxx", None, None, None, None, 5) == "validation"


def test_practice_writes_nothing(tw):
    wrong_attempt(tw, tw.s1)
    before = [tw.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("test_attempts", "attempt_answers", "student_mistakes", "users", "students", "student_medals")]
    r = tp.start(tw.db, tw.t1, "bank", None, None, None, None, 10)
    for q in r["questions"]:
        tp.check(tw.db, q["question_id"], ["b"])
    after = [tw.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("test_attempts", "attempt_answers", "student_mistakes", "users", "students", "student_medals")]
    assert before == after


def test_time_spent_counts_finished_attempts_and_caps(tw):
    a = take(tw, tw.s1, 5)
    tw.db.execute("UPDATE test_attempts SET started_at=?, submitted_at=? WHERE id=?", ("2026-12-01T10:00:00.000000Z", "2026-12-01T10:07:00.000000Z", a))
    t = timespent.of(tw.db, tw.s1)
    assert t["total_sec"] == 420 and t["attempts"] == 1
    b = take(tw, tw.s1, 5)           # tab ochiq qolib ketgan: 5 soat → savoliga 2 daqiqa bilan cheklanadi (10 daqiqa)
    tw.db.execute("UPDATE test_attempts SET started_at=?, submitted_at=? WHERE id=?", ("2026-12-01T10:00:00.000000Z", "2026-12-01T15:00:00.000000Z", b))
    assert timespent.of(tw.db, tw.s1)["total_sec"] == 420 + 600
    assert timespent.of(tw.db, tw.s2)["total_sec"] == 0


def test_teacher_sees_time_in_overview_and_group_list(tw):
    take(tw, tw.s1, 5)
    ov = teacher.student_overview(tw.db, tw.t1, tw.s1)
    assert "total_sec" in ov["time_spent"] and ov["time_spent"]["attempts"] == 1
    rows = {r["id"]: r for r in teacher.group_students(tw.db, tw.t1, tw.g1)}
    assert rows[tw.s1]["time_spent"]["attempts"] == 1 and rows[tw.s2]["time_spent"]["attempts"] == 0
    assert code_of(teacher.student_overview, tw.db, tw.t1, tw.s3) == "forbidden"


def test_data_layout_defaults():
    from app import config
    assert config.DEFAULT_DB.endswith(os.path.join("data", "accounts", "accounts.db"))
    assert config.DEFAULT_CONTENT_DB.endswith(os.path.join("data", "content", "content.db"))
    assert config.DEFAULT_MEDIA.endswith(os.path.join("data", "media"))
    assert os.path.basename(os.path.dirname(config.DATA_DIR)) != "backend" or os.environ.get("BAM_DATA_DIR")


def test_legacy_data_is_moved_once(tmp_path, monkeypatch):
    from app import config
    root = tmp_path / "proj"; (root / "backend" / "data" / "media").mkdir(parents=True)
    (root / "backend" / "data" / "barkamol.db").write_bytes(b"DB")
    (root / "backend" / "data" / "media" / "a.png").write_bytes(b"IMG")
    monkeypatch.setattr(config, "ROOT_DIR", str(root))
    monkeypatch.setattr(config, "DEFAULT_DB", str(root / "data" / "accounts" / "accounts.db"))
    monkeypatch.setattr(config, "DEFAULT_CONTENT_DB", str(root / "data" / "content" / "content.db"))
    monkeypatch.setattr(config, "LEGACY_DB", str(root / "data" / "db" / "barkamol.db"))
    monkeypatch.setattr(config, "DEFAULT_MEDIA", str(root / "data" / "media"))
    config.ensure_data_layout()
    assert (root / "data" / "accounts" / "accounts.db").read_bytes() == b"DB"
    assert (root / "data" / "media" / "a.png").read_bytes() == b"IMG"
    assert not (root / "backend" / "data" / "barkamol.db").exists()
    (root / "backend" / "data").mkdir(exist_ok=True); (root / "backend" / "data" / "barkamol.db").write_bytes(b"OTHER")
    config.ensure_data_layout()                                                            # yangi baza bor: ustiga yozilmaydi
    assert (root / "data" / "accounts" / "accounts.db").read_bytes() == b"DB"


def test_app_bypasses_framework_telemetry():
    """FastAPI.__call__ dagi telemetriya muhitga mos kelmasa so'rovlar 500 bo'lib qolmasin."""
    from app.main import app, _App
    assert isinstance(app, _App) and "__call__" in _App.__dict__


def test_connection_pool_reuses_and_cleans(tmp_path):
    from app import db as dbm
    path = str(tmp_path / "p.db")
    c1 = dbm.acquire(path); dbm.init_db(c1)
    c1.execute("BEGIN IMMEDIATE")                      # so'rov tranzaksiyani yopmay qaytarsa
    dbm.release(path, c1)
    c2 = dbm.acquire(path)
    assert c2 is c1 and not c2.in_transaction          # o'sha ulanish qayta ishlatiladi, yarim tranzaksiya qolmaydi
    dbm.release(path, c2)
    held = [dbm.acquire(path) for _ in range(12)]
    for c in held:
        dbm.release(path, c)                           # pul to'lsa ortiqchasi yopiladi, xato bermaydi
    assert dbm._pools[path].qsize() <= 8


def test_timespent_batch_matches_single(tw):
    for _ in range(2):
        take(tw, tw.s1, 5)
    many = timespent.many(tw.db, [tw.s1, tw.s2, tw.s3])
    assert many[tw.s1] == timespent.of(tw.db, tw.s1) and many[tw.s1]["attempts"] == 2
    assert many[tw.s2]["attempts"] == 0 and timespent.many(tw.db, []) == {}
