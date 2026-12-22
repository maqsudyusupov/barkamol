from datetime import datetime, timedelta, timezone

from app.config import Settings
from app.services import auth, founder, teacher, usage
from conftest import code_of

CFG = Settings(max_failed_logins=5, session_ttl_min=60, session_idle_min=30)


def _login(w, uname):
    return auth.login(w.db, CFG, uname, "Temp-pass-1")


def _uname(w, uid):
    return w.db.execute("SELECT username FROM users WHERE id=?", (uid,)).fetchone()[0]


def test_login_counts_visit_and_online(w):
    assert usage.report(w.db)["now"]["online"] == 0
    _login(w, _uname(w, w.s1)); _login(w, _uname(w, w.s3))
    r = usage.report(w.db)
    assert r["now"]["online"] == 2 and r["now"]["by_role"]["student"] == 2
    assert r["periods"]["today"]["active"] == 2 and r["periods"]["today"]["visits"] == 2
    assert r["selected"]["new_users"] >= 2
    assert sum(r["selected"]["hourly"]) == 2 and len(r["daily"]) == 30 and len(r["weekly"]) == 12 and len(r["monthly"]) == 12
    assert r["daily"][-1]["active"] == 2 and r["weekly"][-1]["active"] == 2 and r["monthly"][-1]["active"] == 2
    assert r["selected"]["top"][0]["minutes"] >= 1


def test_online_goes_offline_after_logout_and_idle(w):
    t = _login(w, _uname(w, w.s1))
    s = auth.validate_session(w.db, CFG, t["token"])
    assert [o["id"] for o in usage.online_users(w.db)] == [w.s1]
    auth.logout(w.db, s["session_id"])
    assert usage.online_users(w.db) == []
    _login(w, _uname(w, w.s1))
    old = (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    w.db.execute("UPDATE user_sessions SET last_seen_at=? WHERE revoked_at IS NULL", (old,))
    assert usage.online_users(w.db) == []


def test_touch_after_a_minute_adds_minutes(w):
    t = _login(w, _uname(w, w.s1))
    old = (datetime.now(timezone.utc) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    w.db.execute("UPDATE user_sessions SET last_seen_at=?", (old,))
    auth.validate_session(w.db, CFG, t["token"])
    r = usage.report(w.db)
    assert r["periods"]["today"]["minutes"] == 2 and r["periods"]["today"]["visits"] == 1


def test_selected_date_role_filter_and_validation(w):
    _login(w, _uname(w, w.s1)); _login(w, _uname(w, w.t1))
    assert usage.report(w.db, role="teacher")["periods"]["today"]["active"] == 1
    assert usage.report(w.db, role="student")["now"]["online"] == 1
    assert usage.report(w.db, "2020-01-01")["selected"]["active"] == 0
    assert code_of(usage.report, w.db, "2999-01-01") == "validation"
    assert code_of(usage.report, w.db, "abc") == "validation"
    assert code_of(usage.report, w.db, None, "hacker") == "validation"


def test_presence_in_user_and_group_lists(w):
    _login(w, _uname(w, w.s1))
    us = {u["id"]: u for u in founder.list_users(w.db, "student", 50)}
    assert us[w.s1]["online"] is True and us[w.s1]["last_seen_at"] and us[w.s2]["online"] is False and us[w.s2]["last_seen_at"] is None
    gs = {s["id"]: s for s in teacher.group_students(w.db, w.t1, w.g1)}
    assert gs[w.s1]["online"] is True and gs[w.s2]["online"] is False
    assert teacher.student_overview(w.db, w.t1, w.s1)["student"]["online"] is True


def test_backfill_from_sessions(w):
    _login(w, _uname(w, w.s1))
    w.db.execute("DELETE FROM usage_daily"); w.db.execute("UPDATE users SET last_seen_at=NULL")
    usage.backfill(w.db)
    assert usage.report(w.db)["periods"]["today"]["active"] == 1
    assert w.db.execute("SELECT last_seen_at FROM users WHERE id=?", (w.s1,)).fetchone()[0]


def test_student_presence_visible_to_other_students_and_hideable(w):
    sw = w
    from app.services import social
    s1, s2 = sw.s1, sw.s2
    auth.login(sw.db, CFG, _uname(sw, s2), "Temp-pass-1")
    p = social.get_profile(sw.db, s1, s2)
    assert p["presence_hidden"] is True and p["online"] is False and p["last_seen_at"] is None   # odatda yashirin
    assert social.get_profile(sw.db, s2, s2)["show_online"] is False
    assert social.set_privacy(sw.db, s2, show_online=True)["show_online"] is True
    p = social.get_profile(sw.db, s1, s2)
    assert p["online"] is True and p["last_seen_at"] and p["presence_hidden"] is False
    assert social.set_privacy(sw.db, s2, show_online=False)["show_online"] is False
    p = social.get_profile(sw.db, s1, s2)
    assert p["presence_hidden"] is True and p["online"] is False and p["last_seen_at"] is None
    assert social.get_profile(sw.db, s2, s2)["show_online"] is False
    assert social.set_privacy(sw.db, s2, show_birth_date=True)["show_online"] is False   # boshqa sozlama tegmaydi
    assert social.get_profile(sw.db, s1, s2)["birth_date"]
    social.set_privacy(sw.db, s2, show_online=True)
    found = social.search(sw.db, s1, sw.db.execute("SELECT first_name FROM students WHERE user_id=?", (s2,)).fetchone()[0])["items"]
    assert any(i["id"] == s2 and i["online"] for i in found)
