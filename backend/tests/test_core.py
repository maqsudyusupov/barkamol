import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.db import connect, init_db
from app.errors import ServiceError
from app.seed import seed
from app.services import auth, founder

CFG = Settings(max_failed_logins=3, session_ttl_min=60, session_idle_min=30)
PW = "Founder-pass-123"


@pytest.fixture()
def db(tmp_path):
    conn = connect(str(tmp_path / "t.db"))
    init_db(conn)
    seed(conn, "founder", PW)
    return conn


def founder_id(db):
    return db.execute("SELECT id FROM users WHERE role='founder'").fetchone()[0]


def make_student(db, name="ali"):
    return founder.create_user(db, CFG, founder_id(db), username=name, password="Temp-pass-1",
                               role="student", first_name="Ali", last_name="Valiyev",
                               birth_date="2005-03-21", course_start_date="2026-11-01")


def test_student_requires_birth_and_course_dates(db):
    kw = dict(username="vali", password="Temp-pass-1", role="student", first_name="Vali", last_name="X")
    assert code_of(founder.create_user, db, CFG, founder_id(db), **kw) == "validation"
    assert code_of(founder.create_user, db, CFG, founder_id(db), birth_date="2005-13-45",
                   course_start_date="2026-11-01", **kw) == "validation"
    kw2 = dict(username="ustoz1", password="Temp-pass-1", role="teacher", first_name="A", last_name="B")
    assert code_of(founder.create_user, db, CFG, founder_id(db), **kw2) == "validation"
    founder.create_user(db, CFG, founder_id(db), birth_date="1990-05-10", **kw2)
    rows = founder.list_users(db, "teacher")
    assert rows[0]["birth_date"] == "1990-05-10" and rows[0]["course_start_date"] is None


def code_of(fn, *a, **k):
    with pytest.raises(ServiceError) as e:
        fn(*a, **k)
    return e.value.code


def test_password_hash_roundtrip(db):
    row = db.execute("SELECT password_hash FROM users WHERE role='founder'").fetchone()
    assert PW not in row[0]
    assert auth.login(db, CFG, "founder", PW)["user"]["role"] == "founder"


def test_wrong_password_and_unknown_user_same_error(db):
    assert code_of(auth.login, db, CFG, "founder", "bad") == "invalid_credentials"
    assert code_of(auth.login, db, CFG, "nobody", "bad") == "invalid_credentials"


def test_second_device_replaces_first_session(db):  # SS-01 (yangi siyosat: yangi kirish eski sessiyani tugatadi)
    r1 = auth.login(db, CFG, "founder", PW)
    r2 = auth.login(db, CFG, "founder", PW)
    assert r1["token"] != r2["token"]
    assert code_of(auth.validate_session, db, CFG, r1["token"]) == "session_replaced"      # eski qurilma xabar oladi
    assert auth.validate_session(db, CFG, r2["token"]) is not None
    assert db.execute("SELECT COUNT(*) FROM user_sessions WHERE revoked_at IS NULL").fetchone()[0] == 1


def test_parallel_logins_leave_exactly_one_active_session(tmp_path):  # SS-02
    path = str(tmp_path / "p.db")
    c = connect(path); init_db(c); seed(c, "founder", PW)
    results, barrier = [], threading.Barrier(6)

    def worker():
        conn = connect(path)
        barrier.wait()
        try:
            auth.login(conn, CFG, "founder", PW); results.append("ok")
        except ServiceError as e:
            results.append(e.code)

    ts = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert results.count("ok") == 6
    assert c.execute("SELECT COUNT(*) FROM user_sessions WHERE revoked_at IS NULL").fetchone()[0] == 1


def test_logout_then_login_elsewhere(db):  # SS-03
    r = auth.login(db, CFG, "founder", PW)
    sess = auth.validate_session(db, CFG, r["token"])
    auth.logout(db, sess["session_id"])
    assert auth.validate_session(db, CFG, r["token"]) is None
    assert auth.login(db, CFG, "founder", PW)["token"] != r["token"]


def test_expired_session_does_not_block_new_login(db):  # SS-03
    r = auth.login(db, CFG, "founder", PW)
    past = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    db.execute("UPDATE user_sessions SET expires_at=?, last_seen_at=?", (past, past))
    assert auth.validate_session(db, CFG, r["token"]) is None
    assert auth.login(db, CFG, "founder", PW)["token"]


def test_force_logout_revokes_and_audits(db):  # SS-04, SS-05
    s = make_student(db)
    r = auth.login(db, CFG, "ali", "Temp-pass-1")
    assert auth.force_logout(db, founder_id(db), s["id"]) == 1
    assert auth.validate_session(db, CFG, r["token"]) is None
    assert db.execute("SELECT COUNT(*) FROM audit_logs WHERE action='session.force_logout'").fetchone()[0] == 1


def test_block_revokes_sessions_and_prevents_login(db):
    s = make_student(db)
    r = auth.login(db, CFG, "ali", "Temp-pass-1")
    founder.set_user_status(db, founder_id(db), s["id"], "blocked")
    assert auth.validate_session(db, CFG, r["token"]) is None
    assert auth.login(db, CFG, "ali", "Temp-pass-1")["user"]["status"] == "blocked"   # o'quvchi kira oladi, lekin faqat «bloklangan» ekranini ko'radi


def test_rate_limit_after_failures(db):
    for _ in range(3):
        code_of(auth.login, db, CFG, "founder", "bad")
    assert code_of(auth.login, db, CFG, "founder", PW) == "too_many_attempts"


def test_token_stored_hashed_only(db):
    r = auth.login(db, CFG, "founder", PW)
    stored = db.execute("SELECT token_hash FROM user_sessions").fetchone()[0]
    assert stored != r["token"] and r["token"] not in stored


def test_assigned_passwords_no_forced_change_and_reset_revokes(db):
    s = make_student(db)
    r = auth.login(db, CFG, "ali", "Temp-pass-1")
    assert r["user"]["must_change_password"] is False                      # birinchi kirishda almashtirish so'ralmaydi
    auth.reset_password(db, CFG, founder_id(db), s["id"], "Another-77")   # esdan chiqsa: Founder/Developer yangisini beradi
    assert auth.validate_session(db, CFG, r["token"]) is None
    assert auth.login(db, CFG, "ali", "Another-77")["user"]["must_change_password"] is False
    auth.change_password(db, CFG, s["id"], "Another-77", "Brand-new-pass-9")   # ixtiyoriy almashtirish ishlaydi


def test_duplicate_username_case_insensitive(db):
    make_student(db, "Ali")
    assert code_of(make_student, db, "ali") == "conflict"


def test_sample_exam_profiles_start_as_draft(db):
    ps = founder.list_exam_profiles(db)
    assert ps and all(p["status"] == "draft" for p in ps)


def test_exam_profile_one_click_lifecycle(db):
    f = founder_id(db)
    pid = founder.list_exam_profiles(db)[0]["id"]
    st = lambda: [x for x in founder.list_exam_profiles(db) if x["id"] == pid][0]["status"]
    founder.set_exam_profile_status(db, f, pid, "publish"); assert st() == "published"
    assert code_of(founder.set_exam_profile_status, db, f, pid, "restore") == "bad_state"
    founder.set_exam_profile_status(db, f, pid, "unpublish"); assert st() == "draft"
    founder.set_exam_profile_status(db, f, pid, "archive"); assert st() == "archived"
    founder.set_exam_profile_status(db, f, pid, "restore"); assert st() == "draft"
    founder.publish_exam_profile(db, f, pid); assert st() == "published"       # manba yozish talab qilinmaydi
    assert code_of(founder.set_exam_profile_status, db, f, pid, "nope") == "validation"


def test_exam_profile_edit_bumps_version_copy_delete(db):
    f = founder_id(db)
    pid = founder.create_exam_profile(db, f, name="T", category="B", question_count=10, duration_seconds=600, pass_threshold=8)["id"]
    get = lambda i: [x for x in founder.list_exam_profiles(db) if x["id"] == i][0]
    founder.update_exam_profile(db, f, pid, name="T2", category="B", question_count=12, duration_seconds=900, pass_threshold=10)
    p = get(pid); assert p["name"] == "T2" and p["version"] == 2 and p["allowed_errors"] == 2
    founder.update_exam_profile(db, f, pid, name="T3", category="B", question_count=12, duration_seconds=900, pass_threshold=10)
    assert get(pid)["version"] == 2                                              # faqat nom o'zgarsa versiya oshmaydi
    assert code_of(founder.update_exam_profile, db, f, pid, name="x", category="B", question_count=5, duration_seconds=600, pass_threshold=9) == "validation"
    assert code_of(founder.update_exam_profile, db, f, pid, name="x", category="B", question_count=5, duration_seconds=600, pass_threshold=3,
                   selection_rules={"per_category": {"999": 5}}) == "validation"
    cp = founder.duplicate_exam_profile(db, f, pid)["id"]
    assert get(cp)["name"].endswith("(nusxa)") and get(cp)["status"] == "draft"
    founder.delete_exam_profile(db, f, cp)
    assert all(x["id"] != cp for x in founder.list_exam_profiles(db))


def test_exam_profile_with_attempts_cannot_be_deleted(w):
    pid = w.profile(n=5, thr=3)
    w.questions(5) if hasattr(w, "questions") else None
    w.db.execute("INSERT INTO test_attempts(student_id,kind,exam_profile_id,feedback_policy,status,started_at,total) VALUES (?, 'exam', ?, 'immediate','scored','2026-01-01T00:00:00Z',5)", (w.s1, pid))
    assert code_of(founder.delete_exam_profile, w.db, w.f, pid) == "in_use"
    founder.set_exam_profile_status(w.db, w.f, pid, "archive")
    assert [x for x in founder.list_exam_profiles(w.db) if x["id"] == pid][0]["attempts"] == 1


def test_audit_written_for_critical_actions(db):
    make_student(db)
    founder.create_branch(db, founder_id(db), "Markaziy filial")
    actions = {r[0] for r in db.execute("SELECT action FROM audit_logs")}
    assert {"user.create", "branch.create", "founder.bootstrap"} <= actions


def test_db_enforces_single_active_session_constraint(db):
    uid = founder_id(db)
    ins = ("INSERT INTO user_sessions(user_id,token_hash,csrf_token,created_at,last_seen_at,expires_at)"
           " VALUES (?,?,?,'a','a','z')")
    db.execute(ins, (uid, "h1", "c"))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(ins, (uid, "h2", "c"))


def test_package_metadata_importable():
    import app
    assert app.APP_NAME == "Barkamol Avto Maktab" and app.APP_VERSION
