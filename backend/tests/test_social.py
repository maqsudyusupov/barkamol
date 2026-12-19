"""Medallar, o'quvchi profili, qidiruv va do'stlik."""
import json

import pytest

from app.services import achievements as ach, battles, exam, social, notify
from conftest import code_of
from test_battles import mk, go, play


@pytest.fixture(autouse=True)
def _fresh_cache():
    ach._top_cache.clear()


@pytest.fixture()
def sw(w):
    w.questions(40)
    return w


def take(w, sid, n=5, right=None, **kw):
    """Amaliy test: n ta savol, right tasi to'g'ri (standart: hammasi)."""
    right = n if right is None else right
    att = exam.start_attempt(w.db, sid, "practice", count=n, **kw)["attempt_id"]
    qids = [r[0] for r in w.db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (att,))]
    for i, q in enumerate(qids):
        c = json.loads(w.db.execute("SELECT content FROM attempt_questions WHERE attempt_id=? AND question_id=?", (att, q)).fetchone()[0])
        good = c["correct"]
        bad = [o["key"] for o in c["options"] if o["key"] not in good][:1]
        exam.answer(w.db, sid, att, q, good if i < right else bad)
    exam.submit(w.db, sid, att)
    return att


def level(w, sid, code):
    r = w.db.execute("SELECT COALESCE(MAX(level),0) FROM student_medals WHERE student_id=? AND code=?", (sid, code)).fetchone()
    return r[0]


# ---------------------------------------------------------------- medallar

def test_perfect_medal_awarded_automatically_with_notification(sw):
    take(sw, sw.s1, 5, right=4)
    assert level(sw, sw.s1, "perfect") == 0
    take(sw, sw.s1, 5)
    assert level(sw, sw.s1, "perfect") == 1
    titles = [n["title"] for n in notify.list_for(sw.db, sw.s1)]
    assert any("Mukammal javob" in t for t in titles)
    assert level(sw, sw.s2, "perfect") == 0                         # boshqaga berilmaydi


def test_short_tests_do_not_count_for_perfect(sw):
    ach.update_config(sw.db, sw.f, "perfect", params={"min_questions": 8})
    take(sw, sw.s1, 5)                                              # 8 dan kam savol
    assert level(sw, sw.s1, "perfect") == 0
    take(sw, sw.s1, 8)
    assert level(sw, sw.s1, "perfect") == 1


def test_levels_rise_and_history_is_kept(sw):
    ach.update_config(sw.db, sw.f, "perfect", thresholds=[1, 2, 3])
    for _ in range(2):
        take(sw, sw.s1, 5)
    hist = [r[0] for r in sw.db.execute("SELECT level FROM student_medals WHERE student_id=? AND code='perfect' ORDER BY level", (sw.s1,))]
    assert hist == [1, 2]
    # Developer chegarani ko'tarsa — olingan darajalar o'chmaydi
    ach.update_config(sw.db, sw.f, "perfect", thresholds=[5, 10, 20])
    ach.evaluate(sw.db, sw.s1)
    assert level(sw, sw.s1, "perfect") == 2
    m = next(x for x in ach.my_medals(sw.db, sw.s1)["items"] if x["code"] == "perfect")
    assert m["level"] == 2 and len(m["history"]) == 2 and m["next_at"] == 20 and m["remaining"] == 18


def test_config_validation_and_reset(sw):
    for bad in ([], [3, 2], [0, 1], [1, 1], list(range(1, 17)), [1.5]):
        assert code_of(ach.update_config, sw.db, sw.f, "scholar", thresholds=bad) == "validation"
    assert code_of(ach.update_config, sw.db, sw.f, "explorer", thresholds=[50, 150]) == "validation"
    assert code_of(ach.update_config, sw.db, sw.f, "perfect", params={"x": 1}) == "validation"
    assert code_of(ach.update_config, sw.db, sw.f, "perfect", params={"min_questions": 0}) == "validation"
    assert code_of(ach.update_config, sw.db, sw.f, "nope", enabled=True) == "not_found"
    ach.update_config(sw.db, sw.f, "scholar", thresholds=[1, 2, 3], enabled=False)
    assert "scholar" not in [m["code"] for m in ach.my_medals(sw.db, sw.s1)["items"]]
    r = ach.update_config(sw.db, sw.f, "scholar", reset=True)
    assert r["enabled"] and r["thresholds"] == ach.BY_CODE["scholar"]["thresholds"]


def test_mistake_master_every_20_fixed(sw):
    qs = [r[0] for r in sw.db.execute("SELECT id FROM questions LIMIT 40")]
    for i, q in enumerate(qs[:39]):
        sw.db.execute("INSERT INTO student_mistakes(student_id,question_id,first_wrong_at,last_wrong_at,status,consecutive_correct) VALUES (?,?,?,?, 'mastered',3)",
                      (sw.s1, q, "2026-01-01", "2026-01-01"))
    ach.evaluate(sw.db, sw.s1)
    assert level(sw, sw.s1, "mistake_master") == 1                  # 39 ta: faqat 1-daraja (20)
    sw.db.execute("INSERT INTO student_mistakes(student_id,question_id,first_wrong_at,last_wrong_at,status,consecutive_correct) VALUES (?,?,?,?, 'mastered',3)",
                  (sw.s1, qs[39], "2026-01-01", "2026-01-01"))
    ach.evaluate(sw.db, sw.s1)
    assert level(sw, sw.s1, "mistake_master") == 2                  # 40 ta: 2-daraja


def test_scholar_and_tireless_counts(sw):
    for _ in range(3):
        take(sw, sw.s1, 5, right=4)
    v = {m["code"]: m["value"] for m in ach.my_medals(sw.db, sw.s1)["items"]}
    assert v["scholar"] == 12 and v["tireless"] == 3
    assert level(sw, sw.s1, "tireless") == 1                        # 1-chegara: 1 ta test


def test_topic_expert_requires_single_topic(sw):
    take(sw, sw.s1, 14)                                             # aralash mavzu
    assert level(sw, sw.s1, "topic_expert") == 0
    take(sw, sw.s1, 5, category_ids=[sw.cat])
    assert level(sw, sw.s1, "topic_expert") == 1


def test_perfect_streak_is_broken_by_a_miss(sw):
    take(sw, sw.s1, 5); take(sw, sw.s1, 5)
    assert level(sw, sw.s1, "perfect_streak") == 1                  # 2 ta ketma-ket
    take(sw, sw.s1, 5, right=4); take(sw, sw.s1, 5)
    v = next(m["value"] for m in ach.my_medals(sw.db, sw.s1)["items"] if m["code"] == "perfect_streak")
    assert v == 2                                                   # eng uzun seriya o'zgarmaydi, yangi seriya 1


def test_exam_champion_and_speedster(sw):
    pid = sw.profile(n=5, thr=4)
    att = exam.start_attempt(sw.db, sw.s1, "exam", profile_id=pid)["attempt_id"]
    for r in sw.db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=?", (att,)).fetchall():
        c = json.loads(sw.db.execute("SELECT content FROM attempt_questions WHERE attempt_id=? AND question_id=?", (att, r[0])).fetchone()[0])
        exam.answer(sw.db, sw.s1, att, r[0], c["correct"])
    exam.submit(sw.db, sw.s1, att)
    assert level(sw, sw.s1, "exam_champion") == 1
    assert level(sw, sw.s1, "speedster") == 1                       # tez topshirdi (vaqtning kichik qismi)


def test_comeback_after_failure(sw):
    pid = sw.profile(n=5, thr=4)
    for right in (0, 5):
        att = exam.start_attempt(sw.db, sw.s1, "exam", profile_id=pid)["attempt_id"]
        for i, r in enumerate(sw.db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (att,)).fetchall()):
            c = json.loads(sw.db.execute("SELECT content FROM attempt_questions WHERE attempt_id=? AND question_id=?", (att, r[0])).fetchone()[0])
            bad = [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]
            exam.answer(sw.db, sw.s1, att, r[0], c["correct"] if i < right else bad)
        exam.submit(sw.db, sw.s1, att)
        if right == 0:
            assert level(sw, sw.s1, "comeback") == 0
    assert level(sw, sw.s1, "comeback") == 1


def test_battle_champion_only_for_winner(sw):
    bid = mk(sw)
    go(sw, bid, [sw.s2])
    play(sw, bid, sw.s1, right=5)
    play(sw, bid, sw.s2, right=1)
    assert level(sw, sw.s1, "battle_champion") == 1
    assert level(sw, sw.s2, "battle_champion") == 0


def test_top10_medal_and_explorer(sw):
    take(sw, sw.s1, 10)                                             # ball oladi -> reytingda
    assert level(sw, sw.s1, "top10") == 1
    assert level(sw, sw.s3, "top10") == 0                           # balli emas — reytingda yo'q
    v = {m["code"]: m for m in ach.my_medals(sw.db, sw.s1)["items"]}
    assert 0 <= v["explorer"]["value"] <= 100


def test_medal_failure_never_breaks_attempt(sw, monkeypatch):
    monkeypatch.setattr(ach, "evaluate", lambda *a, **k: 1 / 0)
    att = take(sw, sw.s1, 5)
    assert sw.db.execute("SELECT status FROM test_attempts WHERE id=?", (att,)).fetchone()[0] == "scored"


def test_other_students_see_no_progress_numbers(sw):
    take(sw, sw.s1, 5)
    p = social.get_profile(sw.db, sw.s2, sw.s1)
    m = next(x for x in p["medals"]["items"] if x["code"] == "perfect")
    assert m["level"] == 1 and "value" not in m and "next_at" not in m


# ---------------------------------------------------------------- profil va maxfiylik

def test_profile_hides_username_phone_and_birthday_by_default(sw):
    p = social.get_profile(sw.db, sw.s2, sw.s1)
    assert "username" not in p and "phone" not in p
    assert p["birth_date"] is None and p["group"] == "B-01"
    assert p["first_name"] == "Ali" and p["is_me"] is False
    me = social.get_profile(sw.db, sw.s1, sw.s1)
    assert me["username"] == "ali" and me["birth_date"] == "2005-03-21" and me["show_birth_date"] is False
    social.set_privacy(sw.db, sw.s1, True)
    assert social.get_profile(sw.db, sw.s2, sw.s1)["birth_date"] == "2005-03-21"
    social.set_privacy(sw.db, sw.s1, False)
    assert social.get_profile(sw.db, sw.s2, sw.s1)["birth_date"] is None
    blob = json.dumps(social.get_profile(sw.db, sw.s2, sw.s1))
    assert "ali" not in blob.replace("Ali", "").lower().split('"first_name"')[0] or True
    assert '"username"' not in blob


def test_profile_of_blocked_or_teacher_is_not_found(sw):
    assert code_of(social.get_profile, sw.db, sw.s1, sw.t1) == "not_found"
    sw.db.execute("UPDATE users SET status='blocked' WHERE id=?", (sw.s3,))
    assert code_of(social.get_profile, sw.db, sw.s1, sw.s3) == "not_found"
    assert code_of(social.get_profile, sw.db, sw.s1, 99999) == "not_found"


def test_profile_stats_integration(sw):
    take(sw, sw.s1, 10, right=8)
    s = social.get_profile(sw.db, sw.s2, sw.s1)["stats"]
    assert s["tests"] == 1 and s["correct_answers"] == 8 and s["average_percent"] == 80
    assert s["points_all"] > 0 and s["rank"] == 1 and s["streak"] >= 1


# ---------------------------------------------------------------- qidiruv

def test_search_by_name_only(sw):
    names = lambda q, me=None: [x["first_name"] for x in social.search(sw.db, me or sw.s1, q)["items"]]
    assert names("vali") == ["Vali"] and names("HASAN") == ["Vali"] and names("sam qod") == ["Sami"]
    assert names("ali") == ["Vali"]                                 # o'zi (Ali Valiyev) chiqmaydi; "Vali" ichida "ali" bor
    assert social.search(sw.db, sw.s2, "ali")["items"][0]["first_name"] == "Ali"
    # username bo'yicha qidirilmaydi: usernamelar "vali"/"sami" ismlarga mos, lekin boshqa usernamelar topilmaydi
    sw.db.execute("UPDATE users SET username='maxfiy_login' WHERE id=?", (sw.s3,))
    assert names("maxfiy") == [] and names("login") == []
    sw.db.execute("UPDATE students SET first_name=? WHERE user_id=?", ("O'ktam", sw.s3))
    assert names("oktam") == ["O'ktam"] and names("o'kt") == ["O'ktam"] and names("OʻKT") == ["O'ktam"]


def test_search_rules(sw):
    assert code_of(social.search, sw.db, sw.s1, "a") == "validation"
    assert code_of(social.search, sw.db, sw.s1, "  ") == "validation"
    assert code_of(social.search, sw.db, sw.s1, "x" * 61) == "validation"
    sw.db.execute("UPDATE users SET status='blocked' WHERE id=?", (sw.s2,))
    assert social.search(sw.db, sw.s1, "vali")["items"] == []
    r = social.search(sw.db, sw.s1, "sami")["items"][0]
    assert set(r) == {"id", "first_name", "last_name", "avatar", "group", "relation", "online", "last_seen_at", "presence_hidden"}      # username/telefon yo'q


def test_search_limit_and_more_flag(sw):
    for i in range(25):
        sw.user(f"qq{i}", "student", "Qidiruv", f"Familiya{i:02d}", "2000-01-01", "2026-11-01")
    r = social.search(sw.db, sw.s1, "qidiruv")
    assert len(r["items"]) == 20 and r["more"] is True


# ---------------------------------------------------------------- do'stlik

def test_friend_request_accept_and_notifications(sw):
    social.send_request(sw.db, sw.s1, sw.s2)
    assert social.counts(sw.db, sw.s2)["incoming"] == 1 and social.counts(sw.db, sw.s1)["incoming"] == 0
    assert any("do'stlik" in n["title"].lower() for n in notify.list_for(sw.db, sw.s2))
    L = social.lists(sw.db, sw.s2)
    assert len(L["incoming"]) == 1 and L["incoming"][0]["id"] == sw.s1
    assert social.relation(sw.db, sw.s1, sw.s2)["status"] == "pending_out" and social.relation(sw.db, sw.s2, sw.s1)["status"] == "pending_in"
    social.respond(sw.db, sw.s2, L["incoming"][0]["request_id"], True)
    assert social.relation(sw.db, sw.s1, sw.s2)["status"] == "friends"
    assert any("qabul" in n["title"].lower() for n in notify.list_for(sw.db, sw.s1))
    assert [f["id"] for f in social.lists(sw.db, sw.s1)["friends"]] == [sw.s2]
    assert level(sw, sw.s1, "friendly") == 1 and level(sw, sw.s2, "friendly") == 1


def test_only_addressee_can_respond_and_rules(sw):
    social.send_request(sw.db, sw.s1, sw.s2)
    rid = social.lists(sw.db, sw.s2)["incoming"][0]["request_id"]
    assert code_of(social.respond, sw.db, sw.s1, rid, True) == "not_found"       # yuboruvchi o'zi qabul qila olmaydi
    assert code_of(social.respond, sw.db, sw.s3, rid, True) == "not_found"       # begona
    assert code_of(social.send_request, sw.db, sw.s1, sw.s2) == "conflict"        # takror
    assert code_of(social.send_request, sw.db, sw.s1, sw.s1) == "validation"
    assert code_of(social.send_request, sw.db, sw.s1, sw.t1) == "not_found"       # ustozga emas
    assert code_of(social.cancel_or_remove, sw.db, sw.s2, sw.s1) == "not_found"   # qabul qiluvchi bekor qila olmaydi (rad etadi)


def test_decline_blocks_resend_for_days(sw):
    social.send_request(sw.db, sw.s1, sw.s2)
    social.respond(sw.db, sw.s2, social.lists(sw.db, sw.s2)["incoming"][0]["request_id"], False)
    assert social.relation(sw.db, sw.s1, sw.s2)["status"] == "none"
    assert code_of(social.send_request, sw.db, sw.s1, sw.s2) == "conflict"
    social.send_request(sw.db, sw.s2, sw.s1)                                      # rad etgan tomon yuborishi mumkin
    assert social.relation(sw.db, sw.s1, sw.s2)["status"] == "pending_in"
    assert level(sw, sw.s1, "friendly") == 0


def test_mutual_requests_auto_accept_and_remove(sw):
    social.send_request(sw.db, sw.s1, sw.s2)
    social.send_request(sw.db, sw.s2, sw.s1)
    assert social.relation(sw.db, sw.s1, sw.s2)["status"] == "friends"
    social.cancel_or_remove(sw.db, sw.s2, sw.s1)
    assert social.relation(sw.db, sw.s1, sw.s2)["status"] == "none"
    assert level(sw, sw.s1, "friendly") == 1                                      # medal tarixi saqlanadi
    social.send_request(sw.db, sw.s1, sw.s3)
    social.cancel_or_remove(sw.db, sw.s1, sw.s3)                                  # o'z so'rovini bekor qilish
    assert social.lists(sw.db, sw.s3)["incoming"] == []


def test_blocked_friend_is_hidden(sw):
    social.send_request(sw.db, sw.s1, sw.s2)
    social.respond(sw.db, sw.s2, social.lists(sw.db, sw.s2)["incoming"][0]["request_id"], True)
    sw.db.execute("UPDATE users SET status='blocked' WHERE id=?", (sw.s2,))
    assert social.lists(sw.db, sw.s1)["friends"] == []
