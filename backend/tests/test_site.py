import pytest

from app.errors import ServiceError
from app.services import site
from conftest import code_of


def _p(**kw):
    d = dict(title="Yangilik", body="Matn", roles=["student"], frequency="once")
    d.update(kw)
    return d


def test_help_roundtrip_and_validation(w):
    r = site.help_get(w.db)
    assert r["version"] and r["blocks"] == [] and r["telegram"] == ""
    blocks = [{"type": "h2", "text": "Savol bormi?"}, {"type": "link", "text": "Sayt", "url": "https://example.com/a"},
              {"type": "paragraph", "text": "Salom"}]
    out = site.help_put(w.db, w.f, "https://t.me/barkamol_admin", "Platforma haqida", blocks)
    assert out["telegram"] == "barkamol_admin" and out["telegram_url"] == "https://t.me/barkamol_admin"
    assert out["blocks"][1]["url"] == "https://example.com/a" and out["about"] == "Platforma haqida"
    assert site.help_put(w.db, w.f, "@Admin_Nom", "", [])["telegram"] == "Admin_Nom"
    assert code_of(site.help_put, w.db, w.f, "x y!", "", []) == "validation"
    assert code_of(site.help_put, w.db, w.f, "", "", [{"type": "link", "text": "x", "url": "javascript:alert(1)"}]) == "validation"


def test_version_history_idempotent(w):
    site.record_version(w.db, "9.9.9")
    site.record_version(w.db, "9.9.9")
    assert [h["version"] for h in site.help_get(w.db)["history"]].count("9.9.9") == 1


def test_popup_targeting_once_always(w):
    st, te = {"id": w.s1, "role": "student"}, {"id": w.t1, "role": "teacher"}
    once = site.popup_save(w.db, w.f, _p())["id"]
    alw = site.popup_save(w.db, w.f, _p(title="Doim", frequency="always", roles=["student", "teacher"]))["id"]
    assert [x["id"] for x in site.popups_pending(w.db, st)] == [once, alw]
    assert [x["id"] for x in site.popups_pending(w.db, te)] == [alw]
    site.popup_seen(w.db, w.s1, once)
    site.popup_seen(w.db, w.s1, alw)
    assert [x["id"] for x in site.popups_pending(w.db, st)] == [alw]          # "har safar" doim qaytadi
    site.popup_reset_seen(w.db, w.f, once)
    assert len(site.popups_pending(w.db, st)) == 2
    site.popup_save(w.db, w.f, _p(is_active=False), once)
    assert [x["id"] for x in site.popups_pending(w.db, st)] == [alw]
    site.popup_delete(w.db, w.f, alw)
    assert site.popups_pending(w.db, st) == []


def test_popup_dates_and_validation(w):
    st = {"id": w.s1, "role": "student"}
    site.popup_save(w.db, w.f, _p(starts_on="2999-01-01"))
    site.popup_save(w.db, w.f, _p(ends_on="2000-01-01"))
    assert site.popups_pending(w.db, st) == []
    for bad in (_p(title=""), _p(roles=[]), _p(roles=["admin"]), _p(frequency="x"), _p(link_url="http://a.uz"),
                _p(link_url="javascript:1", link_label="x"), _p(starts_on="2026-02-01", ends_on="2026-01-01"), _p(media_id=99999)):
        assert code_of(site.popup_save, w.db, w.f, bad) == "validation"
    assert site.popup_save(w.db, w.f, _p(link_url="https://x.uz/a", link_label="Ochish"))["link_url"] == "https://x.uz/a"


def test_gamify_streak_level_goal(w):
    from app.services import student
    g = student.gamify(w.db, w.s1, 0)
    assert g["streak"] == 0 and g["level"] == 1 and g["next_at"] == student.LEVELS[1][0] and g["answered_today"] == 0
    w.db.execute("INSERT INTO xp_events(student_id,kind,points,ref_id,day,created_at) VALUES (?, 'active', 0, 0, date('now'), 'x')", (w.s1,))
    w.db.execute("INSERT INTO xp_events(student_id,kind,points,ref_id,day,created_at) VALUES (?, 'active', 0, 0, date('now','-1 day'), 'x')", (w.s1,))
    g = student.gamify(w.db, w.s1, 130)
    lv = max(i for i, (t, _) in enumerate(student.LEVELS) if t <= 130)       # daraja chegaralari student.LEVELS'dan olinadi (sozlanishi mumkin)
    assert g["streak"] == 2 and g["level"] == lv + 1 and g["level_from"] == student.LEVELS[lv][0] and g["next_at"] == student.LEVELS[lv + 1][0]
    assert "game" in student.dashboard(w.db, w.s1)
