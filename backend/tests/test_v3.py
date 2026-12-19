import pytest

from app.services import points, richtext, structure, teacher, trash
from conftest import code_of


def test_richtext_allowlist_and_classes():
    dirty = richtext.MARK + '<h1>Sarlavha</h1><p onclick="x()">Matn <b>qalin</b> <span class="rt-c-red evil">qizil</span><script>alert(1)</script><img src=x onerror=1></p>'
    out = richtext.prepare(dirty)
    assert "<script" not in out and "onclick" not in out and "<img" not in out and "alert" not in out
    assert "<h1>Sarlavha</h1>" in out and "<b>qalin</b>" in out and 'class="rt-c-red"' in out and "evil" not in out
    assert richtext.prepare("oddiy matn") == "oddiy matn"                    # eski oddiy matn o'zgarmaydi
    assert richtext.plain_text(richtext.MARK + "<p> </p>").strip() == ""      # bo'sh boy matn bo'sh hisoblanadi


def test_structure_trash_guards_and_restore(w):
    f, db = w.f, w.db
    assert code_of(trash.delete_item, db, w.t1, "teacher", "group", w.g1) == "forbidden"     # ustoz tuzilmani o'chira olmaydi
    assert code_of(trash.delete_item, db, f, "founder", "group", w.g1) == "in_use"           # faol o'quvchi bor
    assert code_of(trash.delete_item, db, f, "founder", "branch", w.branch) == "in_use"
    empty = structure.create_group(db, f, w.branch, "B-99", w.course)["id"]
    trash.delete_item(db, f, "founder", "group", empty)
    assert any(x["kind"] == "group" and x["id"] == empty for x in trash.list_trash(db, f, "founder"))
    trash.restore_item(db, f, "founder", "group", empty)
    assert not any(x["kind"] == "group" and x["id"] == empty for x in trash.list_trash(db, f, "founder"))


def test_leaderboard_scopes_and_privacy(w):
    db = w.db
    points._add(db, w.s1, "perfect", 10, 1); points._add(db, w.s2, "perfect", 10, 1); points._add(db, w.s3, "passed", 15, 2)
    g = points.leaderboard_for_student(db, w.s1, "group", "all")
    assert g["total"] == 2 and g["me"]["points"] == 10 and all(x["id"] is None for x in g["items"])    # o'quvchi boshqa o'quvchi id sini ko'rmaydi
    assert g["items"][0]["rank"] == 1 and g["items"][1]["rank"] == 1                                   # teng ball — teng o'rin
    allb = points.leaderboard_for_student(db, w.s1, "all", "all")
    assert allb["total"] == 3 and allb["items"][0]["points"] == 15
    assert len(points.leaderboard_for_staff(db, "branch", "all", branch_id=w.branch)["items"]) >= 2
    assert code_of(points.leaderboard_for_student, db, w.s1, "x", "all") == "validation"


def test_xp_idempotent_per_day(w):
    assert points._add(w.db, w.s1, "correct", 2, 7) is True
    assert points._add(w.db, w.s1, "correct", 2, 7) is False
    assert points.points_of(w.db, w.s1, "all") == 2


def test_teacher_group_mistakes_scope(w):
    r = teacher.group_mistakes(w.db, w.t1, w.g1)
    assert {s["id"] for s in r["students"]} == {w.s1, w.s2}
    assert code_of(teacher.group_mistakes, w.db, w.t2, w.g1) in ("forbidden", "not_found")      # begona guruh
    ov = teacher.student_overview(w.db, w.t1, w.s1)
    assert {"mistakes", "attendance", "points", "topics"} <= set(ov)


# ---------------- rc4: profil va yangi ball tizimi ----------------
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005000201a5f645400000000049454e44ae426082")


def test_profile_avatar_flow_and_leaderboard_avatar(w, tmp_path):
    from app.services import profile
    p = profile.get_profile(w.db, w.s1)
    assert p["role"] == "student" and p["first_name"] and p["avatar"] is None and p["enrollment"]
    assert code_of(profile.set_avatar, w.db, str(tmp_path), w.s1, "x.gif", b"GIF89a" + b"\0" * 20) == "unsupported_media"   # GIF emas
    assert code_of(profile.set_avatar, w.db, str(tmp_path), w.s1, "x.png", PNG + b"\0" * (3 * 1024 * 1024)) == "too_large"
    p = profile.set_avatar(w.db, str(tmp_path), w.s1, "me.png", PNG)
    assert p["avatar"].startswith("/api/v1/media/")
    points._add(w.db, w.s1, "correct", 8, 1)
    row = [x for x in points.leaderboard_for_student(w.db, w.s2, "group", "all")["items"] if x["name"].startswith("Ali")][0]
    assert row["avatar"] == p["avatar"]                                          # boshqa o'quvchilar ham rasmni ko'radi
    assert profile.remove_avatar(w.db, w.s1)["avatar"] is None
    assert profile.brief(w.db, w.s1)["first_name"]
    from app.services import maintenance
    profile.set_avatar(w.db, str(tmp_path), w.s2, "b.png", PNG)
    assert w.db.execute("SELECT avatar_media_id FROM users WHERE id=?", (w.s2,)).fetchone()[0] in maintenance._referenced_media_ids(w.db)


def _event(db, sid, day, pts, kind="x"):
    db.execute("INSERT INTO xp_events(student_id,kind,points,ref_id,day,created_at) VALUES (?,?,?,?,?,'t')", (sid, kind, pts, 0, day))


def test_overall_rating_decays_when_inactive_weekly_does_not_touch_it(w):
    from datetime import date, timedelta
    t = date.fromisoformat(__import__("app.services.common", fromlist=["today"]).today())
    d = lambda n: (t - timedelta(days=n)).isoformat()
    _event(w.db, w.s1, d(20), 100)                       # 20 kun oldin 100 ball, keyin faolsiz
    _event(w.db, w.s2, d(1), 60); _event(w.db, w.s2, d(0), 20)   # faol o'quvchi
    r = points.ratings(w.db, [w.s1, w.s2])
    assert r[w.s1]["earned"] == 100 and r[w.s1]["score"] < 70 and r[w.s1]["idle_days"] == 20      # faolsizlik ballni kamaytiradi
    assert r[w.s2]["score"] == 80 and r[w.s2]["idle_days"] == 0
    assert points._decay(100, 1, 2) == 100 and points._decay(100, 1, 3) == 97                     # 2 kun kechiriladi, keyin 3 %
    assert points._decay(10, 3, 1) == 7 and points._decay(2, 3, 5) == 0                           # kamida 3 ball, 0 dan pastga tushmaydi
    allb = points.board(w.db, [w.s1, w.s2], "all", w.s1, False)
    assert [x["points"] for x in allb["items"]] == [80, r[w.s1]["score"]] and allb["items"][1]["idle_days"] == 20
    wk = points.board(w.db, [w.s1, w.s2], "week", w.s1, False)
    assert wk["items"][-1]["points"] == 0 or wk["items"][0]["points"] <= 80                       # haftalik — faqat shu hafta
    assert points.points_of(w.db, w.s1, "all") == r[w.s1]["score"]                                # haftalik jadval umumiy ballni o'zgartirmaydi


def _run(w, sid, qids, ok_count):
    """Urinish yaratadi: qids ichidan ok_count tasiga to'g'ri, qolganiga noto'g'ri javob beradi va yakunlaydi."""
    from app.services import exam
    a = exam.start_attempt(w.db, sid, "practice", mode="daily", count=len(qids))["attempt_id"]
    rows = w.db.execute("SELECT * FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (a,)).fetchall()
    import json
    for i, r in enumerate(rows):
        c = json.loads(r["content"])
        sel = c["correct"] if i < ok_count else [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]
        exam.answer(w.db, sid, a, r["question_id"], sel)
    exam.submit(w.db, sid, a)
    return a


def test_points_only_for_finished_attempts_with_half_correct(w):
    w.questions(40)
    sk = lambda sid: w.db.execute("SELECT COALESCE(SUM(points),0) FROM xp_events WHERE student_id=?", (sid,)).fetchone()[0]
    from app.services import exam
    a = exam.start_attempt(w.db, w.s1, "practice", count=10)["attempt_id"]       # boshlandi, tashlab ketildi
    assert sk(w.s1) == 0
    exam.submit(w.db, w.s1, a)                                                    # javobsiz yakunlandi
    assert sk(w.s1) == 0
    _run(w, w.s1, list(range(10)), 4)                                             # 40% — ball yo'q
    assert sk(w.s1) == 0
    _run(w, w.s1, list(range(10)), 5)                                             # 50% — 5 ta to'g'ri = +5
    assert sk(w.s1) == 5
    w.db.execute("DELETE FROM xp_events"); w.db.commit()
    _run(w, w.s2, list(range(10)), 10)
    assert sk(w.s2) == 10                                                         # 10 ta to'g'ri = 10 ball, boshqa bonus yo'q
    assert points.points_of(w.db, w.s2, "week") == 10


def test_points_repeat_question_same_day_gives_nothing(w):
    qs = w.questions(10)
    _run(w, w.s1, qs, 10)
    first = points.points_of(w.db, w.s1, "week")
    _run(w, w.s1, qs, 10)                                                         # xuddi shu savollar shu kunda — qo'shimcha ball yo'q
    assert first == 10 and points.points_of(w.db, w.s1, "week") == 10


def test_points_daily_and_lifetime_bonuses(w):
    w.questions(50)
    ev = lambda sid, k: w.db.execute("SELECT COALESCE(SUM(points),0) FROM xp_events WHERE student_id=? AND kind=?", (sid, k)).fetchone()[0]
    for ref in range(1, 100):                                                     # kun ichida 99 ball (qo'lda)
        points._add(w.db, w.s1, "correct", 1, 1000 + ref)
    assert ev(w.s1, "bonus100") == 0
    _run(w, w.s1, list(range(10)), 10)                                            # 99 -> 109: +10 bonus
    assert ev(w.s1, "bonus100") == 10 and ev(w.s1, "bonus200") == 0
    for ref in range(1, 100):
        points._add(w.db, w.s1, "correct", 1, 2000 + ref)                         # 208 ball
    w.db.execute("DELETE FROM xp_events WHERE student_id=? AND kind IN ('correct') AND ref_id<1000", (w.s1,)); w.db.commit()
    _run(w, w.s1, list(range(10)), 10)                                            # bir xil savollar — yangi ball yo'q, lekin kun 200 dan oshgan
    assert ev(w.s1, "bonus200") == 30
    assert ev(w.s1, "bonus600") == 0
    for ref in range(1, 400):
        points._add(w.db, w.s1, "correct", 1, 3000 + ref)
    points.on_attempt_done(w.db, {"student_id": w.s1, "id": 0, "total": 1}, 1, True)   # umrbod >= 600
    assert ev(w.s1, "bonus600") == 50
    points.on_attempt_done(w.db, {"student_id": w.s1, "id": 0, "total": 1}, 1, True)
    assert ev(w.s1, "bonus600") == 50                                             # bir marta


def test_zero_point_students_hidden_until_they_earn(w):
    assert points.board(w.db, [w.s1, w.s2], "all", w.s1, False)["items"] == []
    assert points.board(w.db, [w.s1, w.s2], "week", w.s1, False)["me"] is None
    points._add(w.db, w.s1, "correct", 8, 1)
    b = points.board(w.db, [w.s1, w.s2], "all", w.s2, False)
    assert [x["name"][:3] for x in b["items"]] == ["Ali"] and b["total"] == 1 and b["me"] is None   # Vali hali ball ishlamagan
    assert [x["points"] for x in points.board(w.db, [w.s1, w.s2], "week", w.s1, False)["items"]] == [8]
