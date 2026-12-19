"""Biriktirish markazi: ko'rinish, ko'plab biriktirish/olib tashlash, ustoz doirasi, xabarlar, test topshiriqlari."""
import pytest

from app.services import assignments as asg, content, materials
from conftest import code_of
from test_social import take


def pub_lesson(w, title):
    lid = content.create_lesson(w.db, w.f, title, "Matn")["id"]
    content.set_lesson_status(w.db, w.f, "founder", lid, "published")
    return lid


def pub_material(w, title):
    mid = materials.create(w.db, w.f, title, body="Matn")["id"]
    materials.set_status(w.db, w.f, "founder", mid, "published")
    return mid


def pub_test(w, title, n=5):
    w.questions(10)
    qs = [r[0] for r in w.db.execute("SELECT id FROM questions WHERE status='published' LIMIT ?", (n,))]
    tid = content.create_test(w.db, w.f, title, qs)["id"]
    content.set_test_status(w.db, w.f, "founder", tid, "published")
    return tid


def names(res, i):
    return sorted(g["name"] for g in res[i]["groups"])


def unread(w, uid):
    return w.db.execute("SELECT COUNT(*) FROM notifications WHERE user_id=?", (uid,)).fetchone()[0]


def test_targets_scope(w):
    assert {g["name"] for g in asg.targets(w.db, w.f, "founder")} == {"B-01", "B-02"}
    assert [g["name"] for g in asg.targets(w.db, w.t1, "teacher")] == ["B-01"]
    assert asg.targets(w.db, w.t1, "teacher")[0]["members"] == 2


def test_bulk_add_many_lessons_to_many_groups_and_overview(w):
    l1, l2, l3 = (pub_lesson(w, f"Dars {i}") for i in range(3))
    r = asg.bulk_content(w.db, w.f, "founder", "lesson", [l1, l2, l3], [w.g1, w.g2], "add")
    assert r["added"] == 6 and r["removed"] == 0 and not r["skipped"]
    ov = asg.overview(w.db, w.f, "founder", "lesson", [l1, l2, l3])
    assert all(names(ov, i) == ["B-01", "B-02"] for i in (l1, l2, l3))
    assert asg.bulk_content(w.db, w.f, "founder", "lesson", [l1], [w.g1], "add")["added"] == 0        # takrorlanmaydi


def test_one_notification_per_group_and_none_for_repeat(w):
    ls = [pub_lesson(w, f"D{i}") for i in range(3)]
    before = unread(w, w.s1)
    asg.bulk_content(w.db, w.f, "founder", "lesson", ls, [w.g1], "add")
    assert unread(w, w.s1) == before + 1                                  # 3 ta dars — bitta xabar
    asg.bulk_content(w.db, w.f, "founder", "lesson", ls, [w.g1], "add")
    assert unread(w, w.s1) == before + 1                                  # allaqachon biriktirilgan: yangi xabar yo'q
    assert unread(w, w.s3) == 0                                           # boshqa guruh o'quvchisiga yo'q


def test_remove_and_set_modes(w):
    m1, m2 = pub_material(w, "M1"), pub_material(w, "M2")
    asg.bulk_content(w.db, w.f, "founder", "material", [m1, m2], [w.g1, w.g2], "add")
    assert asg.bulk_content(w.db, w.f, "founder", "material", [m1, m2], [w.g2], "remove")["removed"] == 2
    ov = asg.overview(w.db, w.f, "founder", "material", [m1, m2])
    assert names(ov, m1) == ["B-01"] and names(ov, m2) == ["B-01"]
    r = asg.bulk_content(w.db, w.f, "founder", "material", [m1], [w.g2], "set")            # almashtirish: B-01 chiqadi, B-02 kiradi
    assert (r["added"], r["removed"]) == (1, 1) and names(asg.overview(w.db, w.f, "founder", "material", [m1]), m1) == ["B-02"]
    assert code_of(asg.bulk_content, w.db, w.f, "founder", "material", [m1, m2], [w.g1], "set") == "validation"


def test_unpublished_and_missing_items_are_skipped_not_fatal(w):
    ok = pub_lesson(w, "OK")
    draft = content.create_lesson(w.db, w.f, "Qoralama", "x")["id"]
    r = asg.bulk_content(w.db, w.f, "founder", "lesson", [ok, draft, 99999], [w.g1], "add")
    assert r["added"] == 1 and {(s["id"], s["reason"]) for s in r["skipped"]} == {(draft, "not_published"), (99999, "not_found")}


def test_teacher_scope_cannot_touch_other_groups(w):
    l = pub_lesson(w, "Dars")
    asg.bulk_content(w.db, w.f, "founder", "lesson", [l], [w.g1, w.g2], "add")
    assert code_of(asg.bulk_content, w.db, w.t1, "teacher", "lesson", [l], [w.g2], "add") == "forbidden"
    assert code_of(asg.bulk_content, w.db, w.t1, "teacher", "lesson", [l], [w.g2], "remove") == "forbidden"
    assert names(asg.overview(w.db, w.t1, "teacher", "lesson", [l]), l) == ["B-01"]                  # ustoz B-02 ni ko'rmaydi
    asg.bulk_content(w.db, w.t1, "teacher", "lesson", [l], [], "set")                              # ustoz "set" bilan faqat o'z guruhini olib tashlaydi
    assert names(asg.overview(w.db, w.f, "founder", "lesson", [l]), l) == ["B-02"]


def test_validation_limits(w):
    l = pub_lesson(w, "D")
    assert code_of(asg.bulk_content, w.db, w.f, "founder", "lesson", [], [w.g1], "add") == "validation"
    assert code_of(asg.bulk_content, w.db, w.f, "founder", "lesson", [l], [], "add") == "validation"
    assert code_of(asg.bulk_content, w.db, w.f, "founder", "lesson", [l], [w.g1], "zzz") == "validation"
    assert code_of(asg.bulk_content, w.db, w.f, "founder", "lesson", [l], [424242], "add") == "not_found"
    assert code_of(asg.bulk_content, w.db, w.f, "founder", "lesson", list(range(1, 102)), [w.g1], "add") == "validation"


def test_bulk_tests_overview_revoke(w):
    t1, t2 = pub_test(w, "Test A"), pub_test(w, "Test B")
    r = asg.bulk_tests(w.db, w.f, "founder", [t1, t2], [w.g1, w.g2], "2026-12-06T09:00", "2099-01-01T09:00", 2, 70)
    assert r["created"] == 4 and r["students_notified"] == 3
    ov = asg.overview(w.db, w.f, "founder", "test", [t1, t2])
    assert names(ov, t1) == ["B-01", "B-02"] and ov[t1]["groups"][0]["state"] in ("open", "upcoming") and ov[t1]["groups"][0]["pass_percent"] == 70
    again = asg.bulk_tests(w.db, w.f, "founder", [t1], [w.g1], "2026-12-06T09:00", "2099-01-01T09:00")
    assert again["created"] == 0 and again["skipped"][0]["reason"] == "already_active"
    aid = next(g["assignment_id"] for g in ov[t1]["groups"] if g["name"] == "B-01")
    assert code_of(asg.revoke_test, w.db, w.t2, "teacher", aid) == "forbidden"                         # boshqa guruh ustozi
    assert asg.revoke_test(w.db, w.t1, "teacher", aid)["action"] == "deleted"
    assert names(asg.overview(w.db, w.f, "founder", "test", [t1]), t1) == ["B-02"]


def test_revoke_with_attempts_closes_instead_of_deleting(w):
    t = pub_test(w, "Test")
    asg.bulk_tests(w.db, w.f, "founder", [t], [w.g1], "2026-01-01T09:00", "2099-01-01T09:00")
    aid = w.db.execute("SELECT id FROM test_assignments WHERE test_id=?", (t,)).fetchone()[0]
    w.db.execute("INSERT INTO test_attempts(student_id,kind,feedback_policy,status,started_at,total,assignment_id) VALUES (?,?,?,?,?,?,?)",
                 (w.s1, "assignment", "after_submit", "in_progress", "2026-12-05T10:00:00.000000Z", 5, aid))
    assert asg.revoke_test(w.db, w.f, "founder", aid)["action"] == "closed"
    assert w.db.execute("SELECT COUNT(*) FROM test_assignments WHERE id=?", (aid,)).fetchone()[0] == 1
    assert code_of(asg.revoke_test, w.db, w.f, "founder", aid) == "conflict"                           # muddati tugagan


def test_bulk_tests_validation(w):
    t = pub_test(w, "T")
    draft = content.create_test(w.db, w.f, "Draft", [r[0] for r in w.db.execute("SELECT id FROM questions LIMIT 3")])["id"]
    assert code_of(asg.bulk_tests, w.db, w.f, "founder", [t], [w.g1], "2026-12-06T10:00", "2026-12-06T09:00") == "validation"
    assert code_of(asg.bulk_tests, w.db, w.t1, "teacher", [t], [w.g2], "2026-12-06T09:00", "2099-01-01T09:00") == "forbidden"
    r = asg.bulk_tests(w.db, w.f, "founder", [draft], [w.g1], "2026-12-06T09:00", "2099-01-01T09:00")
    assert r["created"] == 0 and r["skipped"][0]["reason"] == "not_published"
