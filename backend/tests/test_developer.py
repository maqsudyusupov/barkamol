import sqlite3

import pytest

from app import db as dbm
from app.config import Settings
from app.db import connect, init_db
from app.seed import seed, seed_developer
from app.services import auth, content, founder, trash
from conftest import code_of

CFG = Settings(max_failed_logins=3, session_ttl_min=60, session_idle_min=30)
LONG = "Developer-pass-2026"


@pytest.fixture()
def dev(w):
    seed_developer(w.db, "dev", LONG)
    return w.db.execute("SELECT id FROM users WHERE role='developer'").fetchone()[0]


def mk(db, actor, role, name, actor_role="developer", pw="Temp-pass-1", **kw):
    return founder.create_user(db, CFG, actor, username=name, password=pw, role=role, actor_role=actor_role,
                               first_name="A", last_name="B", **kw)


def test_old_db_migrates_to_developer_role(tmp_path):
    path = str(tmp_path / "old.db")
    raw = sqlite3.connect(path)
    raw.executescript(dbm.SCHEMA.replace("'founder','developer'", "'founder'").replace("'developer','founder'", "'founder'"))
    raw.commit(); raw.close()
    c = connect(path)
    init_db(c)
    seed_developer(c, "dev", LONG)
    assert c.execute("SELECT role FROM users WHERE username='dev'").fetchone()[0] == "developer"


def test_developer_creates_all_roles_founder_cannot_touch_privileged(w, dev):
    f2 = mk(w.db, dev, "founder", "founder2", pw=LONG)["id"]
    mk(w.db, dev, "developer", "dev2", pw=LONG)
    assert code_of(mk, w.db, w.f, "founder", "x1", "founder", pw=LONG) == "forbidden"
    assert code_of(mk, w.db, w.f, "developer", "x2", "founder", pw=LONG) == "forbidden"
    mk(w.db, w.f, "teacher", "ustoz9", "founder", birth_date="1990-01-01")
    assert code_of(founder.set_user_status, w.db, w.f, f2, "blocked", "founder") == "forbidden"
    assert code_of(auth.reset_password, w.db, CFG, w.f, f2, LONG + "x", "founder") == "forbidden"
    founder.set_user_status(w.db, dev, f2, "blocked", "developer")


def test_password_policy_by_role(w, dev):
    assert code_of(mk, w.db, dev, "founder", "f3", pw="Short-pass1") == "validation"       # <12
    mk(w.db, dev, "student", "kichik", pw="Pass-1234", birth_date="2005-01-01", course_start_date="2026-11-01")


def test_user_delete_restore_and_guards(w, dev):
    founder.set_user_status(w.db, w.f, w.s1, "archived", "founder")
    assert code_of(auth.login, w.db, CFG, "ali", "Temp-pass-1") in ("account_blocked", "invalid_credentials", "account_archived")
    assert all(u["id"] != w.s1 for u in founder.list_users(w.db, "student"))
    assert any(u["id"] == w.s1 for u in founder.list_users(w.db, "student", status="archived"))
    founder.set_user_status(w.db, w.f, w.s1, "active", "founder")
    assert auth.login(w.db, CFG, "ali", "Temp-pass-1")["token"]
    assert code_of(founder.set_user_status, w.db, dev, dev, "blocked", "developer") == "conflict"
    other = mk(w.db, dev, "developer", "dev2", pw=LONG)["id"]
    founder.set_user_status(w.db, dev, other, "blocked", "developer")
    assert code_of(founder.set_user_status, w.db, other, dev, "archived", "developer") in ("conflict", "forbidden")


def _qs(w):
    return w.questions(12)


def test_trash_owner_rules_and_visibility(w):
    q = content.create_question(w.db, w.t1, w.cat, {"text": "T?", "options": [{"key": "a", "text": "1"}, {"key": "b", "text": "2"}], "correct": ["a"]})["id"]
    assert code_of(trash.delete_item, w.db, w.t2, "teacher", "question", q) == "forbidden"
    trash.delete_item(w.db, w.t1, "teacher", "question", q)
    assert code_of(trash.delete_item, w.db, w.t1, "teacher", "question", q) == "conflict"
    assert [x["id"] for x in trash.list_trash(w.db, w.t1, "teacher")] == [q]
    assert trash.list_trash(w.db, w.t2, "teacher") == []
    assert [x["id"] for x in trash.list_trash(w.db, w.f, "founder")] == [q]
    assert all(x["id"] != q for x in content.list_questions(w.db, "founder", w.f))
    assert code_of(content.set_question_status, w.db, w.t1, "teacher", q, "pending") in ("not_found", "conflict", "forbidden")
    assert code_of(trash.restore_item, w.db, w.t2, "teacher", "question", q) == "forbidden"
    trash.restore_item(w.db, w.t1, "teacher", "question", q)
    assert any(x["id"] == q for x in content.list_questions(w.db, "founder", w.f))


def test_deleted_test_hidden_from_students_and_purge_rules(w):
    ids = _qs(w)
    t = content.create_test(w.db, w.f, "Test A", ids)["id"]
    content.set_test_status(w.db, w.f, "founder", t, "published")
    trash.delete_item(w.db, w.f, "founder", "test", t)
    assert code_of(trash.purge_item, w.db, w.f, "question", ids[0]) == "conflict"          # korzinkada emas
    trash.purge_item(w.db, w.f, "test", t)
    assert w.db.execute("SELECT COUNT(*) FROM test_collections WHERE id=?", (t,)).fetchone()[0] == 0


def test_purge_refuses_items_with_attempt_history(w):
    from app.services import exam
    ids = _qs(w)
    t = content.create_test(w.db, w.f, "Test B", ids[:5])["id"]
    content.set_test_status(w.db, w.f, "founder", t, "published")
    content.assign_test(w.db, w.f, "founder", t, "student", w.s1, "2020-01-01T00:00:00Z", "2099-01-01T00:00:00Z")
    a = exam.start_attempt(w.db, w.s1, "assignment", test_id=t, assignment_id=w.db.execute("SELECT id FROM test_assignments").fetchone()[0])
    assert a
    trash.delete_item(w.db, w.f, "founder", "test", t)
    assert code_of(trash.purge_item, w.db, w.f, "test", t) == "in_use"
    assert trash.purge_all(w.db, w.f)["kept"] >= 1


def test_lesson_and_material_trash(w):
    l = content.create_lesson(w.db, w.f, "Dars", "Matn")["id"]
    trash.delete_item(w.db, w.f, "founder", "lesson", l)
    assert all(x["id"] != l for x in content.list_lessons(w.db, "founder", w.f))
    trash.restore_item(w.db, w.f, "founder", "lesson", l)
    trash.delete_item(w.db, w.f, "founder", "lesson", l)
    assert trash.purge_all(w.db, w.f)["purged"] == 1


def test_blocked_student_can_login_but_only_sees_help(w):
    from app.deps import _blocked_ok
    from app.services import founder, auth
    w.db.execute("UPDATE users SET status='blocked' WHERE id=?", (w.s1,)); 
    name = w.db.execute("SELECT username FROM users WHERE id=?", (w.s1,)).fetchone()[0]
    r = auth.login(w.db, CFG, name, "Temp-pass-1")
    assert r["user"]["status"] == "blocked"
    sess = auth.validate_session(w.db, CFG, r["token"])
    assert sess and sess["status"] == "blocked"
    class Rq:
        def __init__(s, m, p): s.method = m; s.url = type("U", (), {"path": p})()
    assert _blocked_ok(Rq("GET", "/api/v1/auth/me"), w.db) and _blocked_ok(Rq("GET", "/api/v1/help"), w.db)
    assert _blocked_ok(Rq("POST", "/api/v1/auth/logout"), w.db)
    assert not _blocked_ok(Rq("GET", "/api/v1/lessons"), w.db)
    assert not _blocked_ok(Rq("POST", "/api/v1/help"), w.db)
    assert not _blocked_ok(Rq("GET", "/api/v1/media/1"), w.db)
    w.db.execute("UPDATE users SET status='archived' WHERE id=?", (w.s1,))
    assert code_of(auth.login, w.db, CFG, name, "Temp-pass-1") == "account_blocked"
