"""Student Battle: qoidalar, xavfsizlik, nofaollik va natijalarni yashirish."""
import json
from datetime import timedelta

import pytest

from app.services import battles, exam
from conftest import code_of


def iso(delta=0):
    return exam._iso(exam._now() + timedelta(seconds=delta))


@pytest.fixture()
def bw(w):
    w.questions(40)
    return w


def mk(w, creator=None, count=5, mode="accuracy", timed=False, players=5, **kw):
    r = battles.create_battle(w.db, creator or w.s1, kw.get("title", "Test Battle"), kw.get("source", "bank"), kw.get("cats"), kw.get("test_id"), count, timed, mode, players)
    return r["id"]


def go(w, bid, joiners=(), **kw):
    """Lobby -> o'yin (sanoq o'tib ketgan deb)."""
    for s in joiners:
        battles.join(w.db, s, bid)
    b = w.db.execute("SELECT creator_id FROM battles WHERE id=?", (bid,)).fetchone()
    battles.start(w.db, b[0], bid)
    row = w.db.execute("SELECT question_count,timed FROM battles WHERE id=?", (bid,)).fetchone()
    w.db.execute("UPDATE battles SET go_at=?, deadline_at=? WHERE id=?", (iso(-1), iso(-1 + row[0] * 30) if row[1] else None, bid))


def play(w, bid, sid, right, stop=None):
    """right: nechta savolga to'g'ri javob; qolganlariga noto'g'ri. stop: shuncha savoldan keyin to'xtaydi."""
    n_total = w.db.execute("SELECT question_count FROM battles WHERE id=?", (bid,)).fetchone()[0]
    last = None
    for n in range(1, (stop or n_total) + 1):
        battles.get_question(w.db, sid, bid)
        c = json.loads(w.db.execute("SELECT content FROM battle_questions WHERE battle_id=? AND order_number=?", (bid, n)).fetchone()[0])
        pick = c["correct"] if n <= right else [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]
        last = battles.answer(w.db, sid, bid, n, pick)
    return last


# ---------------------------------------------------------------- yaratish

def test_create_validation(bw):
    for kw in (dict(title="ab"), dict(title="x" * 61), dict(count=7), dict(mode="duel"), dict(players=1), dict(players=51), dict(source="x")):
        with pytest.raises(Exception) as e:
            mk(bw, **{"count": kw.get("count", 5), "mode": kw.get("mode", "accuracy"), "players": kw.get("players", 5),
                      **{k: v for k, v in kw.items() if k in ("title", "source")}})
        assert getattr(e.value, "code", "") == "validation"
    assert mk(bw, count=40) > 0       # bazada 40 ta savol bor: 40 ta ruxsat etilgan


def test_not_enough_questions_and_categories(w):
    w.questions(6)
    assert code_of(battles.create_battle, w.db, w.s1, "Katta Battle", "bank", None, None, 10, False, "accuracy", 5) == "not_enough_questions"
    assert code_of(battles.create_battle, w.db, w.s1, "Mavzu", "bank", [99999], None, 5, False, "accuracy", 5) == "validation"
    assert code_of(battles.create_battle, w.db, w.s1, "Mavzu", "bank", [w.cat], None, 5, False, "accuracy", 5) == "not_enough_questions"   # 6 tadan 3 tasi shu mavzuda


def test_category_pool_limits(w):
    w.questions(10)      # 5 + 5 mavzu bo'yicha
    assert code_of(battles.create_battle, w.db, w.s1, "Mavzu", "bank", [w.cat], None, 10, False, "accuracy", 5) == "not_enough_questions"
    assert mk(w, count=5, cats=[w.cat, w.cat2]) > 0


def test_unpublished_and_needs_image_excluded(w):
    w.questions(5, publish=False)
    assert code_of(battles.create_battle, w.db, w.s1, "Nashrsiz", "bank", None, None, 5, False, "accuracy", 5) == "not_enough_questions"


def test_one_active_battle_per_student(bw):
    bid = mk(bw)
    assert code_of(mk, bw) == "already_in_battle"
    other = mk(bw, bw.s2)
    assert code_of(battles.join, bw.db, bw.s1, other) == "already_in_battle"
    assert code_of(battles.join, bw.db, bw.s2, bid) == "already_in_battle"
    battles.leave(bw.db, bw.s2, other)       # yaratuvchi chiqsa bekor bo'ladi va joy bo'shaydi
    assert bw.db.execute("SELECT status FROM battles WHERE id=?", (other,)).fetchone()[0] == "cancelled"
    battles.join(bw.db, bw.s2, bid)


# ---------------------------------------------------------------- lobby

def test_lobby_visible_join_and_start_rules(bw):
    bid = mk(bw, title="Yo'l belgilari jangi", mode="kahoot", timed=True, players=3)
    lst = battles.list_open(bw.db, bw.s2)
    row = next(x for x in lst["items"] if x["id"] == bid)
    assert row["title"] == "Yo'l belgilari jangi" and row["creator"]["name"] == "Ali V." and row["players"] == 1 and row["game_mode"] == "kahoot" and row["timed"] and not row["joined"]
    assert code_of(battles.start, bw.db, bw.s1, bid) == "not_enough_players"          # kamida 2 kishi
    battles.join(bw.db, bw.s2, bid)
    assert code_of(battles.start, bw.db, bw.s2, bid) == "forbidden"                    # faqat yaratuvchi
    st = battles.get_state(bw.db, bw.s2, bid)
    assert st["can_start"] is False and st["is_creator"] is False and len(st["participants"]) == 2
    assert battles.get_state(bw.db, bw.s1, bid)["can_start"] is True
    battles.start(bw.db, bw.s1, bid)
    assert code_of(battles.join, bw.db, bw.s3, bid) == "battle_started"                # boshlangach qo'shilib bo'lmaydi
    assert code_of(battles.start, bw.db, bw.s1, bid) == "battle_started"
    assert all(x["id"] != bid for x in battles.list_open(bw.db, bw.s3)["items"])


def test_lobby_full(bw):
    bid = mk(bw, players=2)
    battles.join(bw.db, bw.s2, bid)
    assert code_of(battles.join, bw.db, bw.s3, bid) == "battle_full"


def test_creator_cancel_and_leave(bw):
    bid = mk(bw)
    battles.join(bw.db, bw.s2, bid)
    battles.leave(bw.db, bw.s2, bid)
    assert battles.get_state(bw.db, bw.s1, bid)["players"] == 1
    battles.join(bw.db, bw.s2, bid)
    assert code_of(battles.cancel, bw.db, bw.s2, bid) == "forbidden"
    battles.cancel(bw.db, bw.s1, bid)
    assert code_of(battles.join, bw.db, bw.s3, bid) == "battle_started"
    battles.create_battle(bw.db, bw.s1, "Yangi", "bank", None, None, 5, False, "accuracy", 5)    # joy bo'shadi


# ---------------------------------------------------------------- jarayon

def test_same_questions_same_order_and_no_answer_leak(bw):
    bid = mk(bw, count=10)
    go(bw, bid, [bw.s2, bw.s3])
    seen = {}
    for s in (bw.s1, bw.s2, bw.s3):
        q = battles.get_question(bw.db, s, bid)
        assert "correct" not in q and "explanation" not in q and "correct" not in json.dumps(q)
        seen[s] = (q["text"], [o["key"] for o in q["options"]])
    assert len(set(map(str, seen.values()))) == 1
    ids = {s: [] for s in seen}
    for s in seen:
        play(bw, bid, s, right=10)
    orders = bw.db.execute("SELECT order_number,question_id FROM battle_questions WHERE battle_id=? ORDER BY order_number", (bid,)).fetchall()
    assert [o[0] for o in orders] == list(range(1, 11)) and len({o[1] for o in orders}) == 10


def test_state_never_shows_scores_before_finish(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s1, right=5)
    st = battles.get_state(bw.db, bw.s1, bid)
    blob = json.dumps(st)
    assert st["status"] == "active" and st["me"]["waiting"] is True
    assert "score" not in blob and "rank" not in blob and "correct" not in blob
    assert code_of(battles.results, bw.db, bw.s1, bid) == "not_finished"             # o'ziga ham ochilmaydi
    assert code_of(battles.get_question, bw.db, bw.s1, bid) == "not_playing"
    assert code_of(battles.results, bw.db, bw.s2, bid) == "not_found"                # hali tugatmaganda natijasi yo'q
    assert battles.history(bw.db, bw.s1) == []                                       # tarixda ham yo'q
    st2 = battles.get_state(bw.db, bw.s2, bid)
    assert [p["state"] for p in st2["participants"] if p["me"]] == ["playing"] and st2["finished_players"] == 1


def test_finish_reveals_and_ranks_accuracy(bw):
    bid = mk(bw, count=5)
    go(bw, bid, [bw.s2, bw.s3])
    play(bw, bid, bw.s1, right=3)
    play(bw, bid, bw.s2, right=5)
    assert battles.get_state(bw.db, bw.s2, bid)["status"] == "active"
    play(bw, bid, bw.s3, right=3)
    r = battles.results(bw.db, bw.s1, bid)
    assert r["status"] == "finished" and r["players"] == 3
    assert [x["rank"] for x in r["items"]][0] == 1 and r["items"][0]["correct"] == 5 and r["items"][0]["name"].startswith("Vali")
    assert {x["correct"] for x in r["items"]} == {5, 3} and r["me"]["wrong"] == 2 and r["me"]["unanswered"] == 0 and r["me"]["score"] == 300
    assert r["items"][1]["correct"] == 3 and r["items"][2]["correct"] == 3
    assert r["items"][1]["total_ms"] <= r["items"][2]["total_ms"]                   # teng bo'lsa tezroq yuqori
    h = battles.history(bw.db, bw.s1)
    assert len(h) == 1 and h[0]["players"] == 3 and h[0]["rank"] in (2, 3) and h[0]["correct"] == 3 and h[0]["game_mode"] == "accuracy"
    assert bw.db.execute("SELECT COUNT(*) FROM notifications WHERE title='Battle yakunlandi'").fetchone()[0] == 3
    assert code_of(battles.results, bw.db, bw.s3 + 999, bid) == "not_found"


def test_kahoot_speed_scoring(bw):
    bid = mk(bw, count=5, mode="kahoot")
    go(bw, bid, [bw.s2])
    for s, delay in ((bw.s1, 20), (bw.s2, 1)):
        for n in range(1, 6):
            battles.get_question(bw.db, s, bid)
            bw.db.execute("UPDATE battle_participants SET q_served_at=? WHERE battle_id=? AND student_id=?", (iso(-delay), bid, s))
            c = json.loads(bw.db.execute("SELECT content FROM battle_questions WHERE battle_id=? AND order_number=?", (bid, n)).fetchone()[0])
            r = battles.answer(bw.db, s, bid, n, c["correct"])
        assert r["points"] > 500
    res = battles.results(bw.db, bw.s1, bid)
    fast, slow = res["items"][0], res["items"][1]
    assert fast["name"].startswith("Vali") and fast["score"] > slow["score"] and 2500 < slow["score"] < fast["score"] <= 5000 and fast["rank"] == 1 and slow["rank"] == 2
    assert fast["correct"] == slow["correct"] == 5


def test_wrong_answer_gives_no_points_and_time_is_server_side(bw):
    bid = mk(bw, mode="kahoot")
    go(bw, bid, [bw.s2])
    battles.get_question(bw.db, bw.s1, bid)
    c = json.loads(bw.db.execute("SELECT content FROM battle_questions WHERE battle_id=? AND order_number=1", (bid,)).fetchone()[0])
    wrong = [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]
    r = battles.answer(bw.db, bw.s1, bid, 1, wrong)
    assert r["is_correct"] is False and r["points"] == 0 and r["correct"] == c["correct"]
    ms = bw.db.execute("SELECT response_ms FROM battle_answers WHERE battle_id=? AND student_id=?", (bid, bw.s1)).fetchone()[0]
    assert 0 <= ms < 5000


def test_answer_rules(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    assert code_of(battles.answer, bw.db, bw.s1, bid, 1, ["a"]) == "not_served"       # savolni ko'rmasdan javob berib bo'lmaydi
    battles.get_question(bw.db, bw.s1, bid)
    key = json.loads(bw.db.execute("SELECT content FROM battle_questions WHERE battle_id=? AND order_number=1", (bid,)).fetchone()[0])["options"][0]["key"]
    assert code_of(battles.answer, bw.db, bw.s1, bid, 99, [key]) == "not_found"
    assert code_of(battles.answer, bw.db, bw.s1, bid, 1, ["zzz"]) == "validation"
    assert code_of(battles.answer, bw.db, bw.s1, bid, 1, []) == "validation"
    r1 = battles.answer(bw.db, bw.s1, bid, 1, [key])
    r2 = battles.answer(bw.db, bw.s1, bid, 1, [key])                                  # internet uzilib qayta yuborilgan javob
    assert r2["duplicate"] is True and r2["is_correct"] == r1["is_correct"] and r2["points"] == r1["points"]
    other = [o["key"] for o in json.loads(bw.db.execute("SELECT content FROM battle_questions WHERE battle_id=? AND order_number=1", (bid,)).fetchone()[0])["options"] if o["key"] != key][0]
    assert code_of(battles.answer, bw.db, bw.s1, bid, 1, [other]) == "already_answered"   # o'zgartirib bo'lmaydi
    assert bw.db.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (bid, bw.s1)).fetchone()[0] == 1
    assert code_of(battles.answer, bw.db, bw.s1, bid, 3, [key]) == "out_of_order"
    assert code_of(battles.answer, bw.db, bw.s3, bid, 1, [key]) == "not_found"        # ishtirokchi emas


def test_countdown_before_go(bw):
    bid = mk(bw)
    for s in (bw.s2,):
        battles.join(bw.db, s, bid)
    battles.start(bw.db, bw.s1, bid)
    q = battles.get_question(bw.db, bw.s1, bid)
    assert q["starts_in"] >= 1 and "text" not in q
    assert code_of(battles.answer, bw.db, bw.s1, bid, 1, ["a"]) == "not_started"


def test_reconnect_resumes_same_question_without_resetting_timer(bw):
    bid = mk(bw, mode="kahoot")
    go(bw, bid, [bw.s2])
    a = battles.get_question(bw.db, bw.s1, bid)
    bw.db.execute("UPDATE battle_participants SET q_served_at=? WHERE battle_id=? AND student_id=?", (iso(-7), bid, bw.s1))
    b = battles.get_question(bw.db, bw.s1, bid)                    # sahifa yangilandi
    assert b["text"] == a["text"] and b["order_number"] == 1 and b["elapsed_ms"] >= 6500
    st = battles.get_state(bw.db, bw.s1, bid)
    assert st["me"]["answered"] == 0 and st["me"]["playing"]


# ---------------------------------------------------------------- vaqt va nofaollik

def test_timed_battle_deadline_autofinishes_remaining(bw):
    bid = mk(bw, count=5, timed=True)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s1, right=2, stop=2)
    w2 = bw
    w2.db.execute("UPDATE battles SET deadline_at=? WHERE id=?", (iso(-1), bid))
    assert code_of(battles.answer, bw.db, bw.s1, bid, 3, ["a"]) in ("time_expired", "not_served")
    battles.tick(bw.db)
    r = battles.results(bw.db, bw.s1, bid)
    me = r["me"]
    assert r["end_reason"] == "time_expired" and me["correct"] == 2 and me["unanswered"] == 3 and r["items"][0]["name"].startswith("Ali")
    assert [x["unanswered"] for x in r["items"]] == [3, 5]
    st = battles.get_state(bw.db, bw.s1, bid)
    assert st["time_limit_seconds"] == 150 and st["status"] == "finished"


def test_untimed_has_no_timer(bw):
    bid = mk(bw, timed=False)
    go(bw, bid, [bw.s2])
    q = battles.get_question(bw.db, bw.s1, bid)
    assert q["remaining_seconds"] is None and battles.get_state(bw.db, bw.s1, bid)["time_limit_seconds"] is None


def test_inactive_participant_is_dropped_so_others_do_not_wait(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2, bw.s3])
    play(bw, bid, bw.s1, right=5)
    play(bw, bid, bw.s2, right=4)
    assert battles.get_state(bw.db, bw.s1, bid)["status"] == "active"
    bw.db.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (iso(-battles.ACTIVE_IDLE - 5), bid, bw.s3))
    battles.tick(bw.db)
    r = battles.results(bw.db, bw.s1, bid)
    assert r["players"] == 3 and next(x for x in r["items"] if x["name"].startswith("Sami"))["unanswered"] == 5
    assert next(x for x in r["items"] if x["name"].startswith("Sami"))["reason"] == "inactive" and r["items"][-1]["name"].startswith("Sami")
    assert bw.db.execute("SELECT active FROM battle_participants WHERE battle_id=? AND student_id=?", (bid, bw.s3)).fetchone()[0] == 0
    bw2 = mk(bw, bw.s3)                          # nofaol o'quvchi ham boshqa Battle yarata oladi
    assert bw2 != bid


def test_inactive_creator_ends_battle_for_everyone(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2, bw.s3])
    play(bw, bid, bw.s2, right=5)
    play(bw, bid, bw.s3, right=2, stop=2)
    bw.db.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (iso(-battles.ACTIVE_IDLE - 5), bid, bw.s1))
    battles.tick(bw.db, bid)
    r = battles.results(bw.db, bw.s2, bid)
    assert r["end_reason"] == "creator_inactive" and r["players"] == 3 and r["items"][0]["name"].startswith("Vali")
    assert bw.db.execute("SELECT COUNT(*) FROM battle_participants WHERE battle_id=? AND active=1", (bid,)).fetchone()[0] == 0


def test_finished_creator_does_not_count_as_inactive(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s1, right=5)
    bw.db.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (iso(-3600), bid, bw.s1))
    battles.tick(bw.db, bid)
    assert battles.get_state(bw.db, bw.s2, bid)["status"] == "active"                  # tugatib chiqib ketgan yaratuvchi Battle'ni to'xtatmaydi


def test_lobby_inactivity_rules(bw):
    bid = mk(bw)
    battles.join(bw.db, bw.s2, bid)
    bw.db.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (iso(-battles.LOBBY_IDLE - 5), bid, bw.s2))
    battles.tick(bw.db, bid)
    assert battles.get_state(bw.db, bw.s1, bid)["players"] == 1                        # jim qolgan joyni band qilib turmaydi
    battles.join(bw.db, bw.s2, bid)
    bw.db.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (iso(-battles.CREATOR_LOBBY_IDLE - 5), bid, bw.s1))
    battles.tick(bw.db)
    assert bw.db.execute("SELECT status,end_reason FROM battles WHERE id=?", (bid,)).fetchone()[:] == ("cancelled", "creator_inactive")
    assert bw.db.execute("SELECT COUNT(*) FROM battle_participants WHERE battle_id=? AND active=1", (bid,)).fetchone()[0] == 0
    assert bw.db.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND title='Battle bekor qilindi'", (bw.s2,)).fetchone()[0] == 1


def test_start_skips_participant_who_left_the_page(bw):
    bid = mk(bw)
    battles.join(bw.db, bw.s2, bid)
    battles.join(bw.db, bw.s3, bid)
    bw.db.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (iso(-60), bid, bw.s3))
    assert battles.start(bw.db, bw.s1, bid)["players"] == 2


def test_forfeit_during_game_saves_result(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s2, right=2, stop=2)
    battles.leave(bw.db, bw.s2, bid)
    play(bw, bid, bw.s1, right=5)
    r = battles.results(bw.db, bw.s2, bid)
    assert r["me"]["correct"] == 2 and r["me"]["unanswered"] == 3 and r["me"]["rank"] == 2


def test_finished_student_can_start_another_battle_while_waiting(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s1, right=5)
    assert [x["id"] for x in battles.list_open(bw.db, bw.s1)["waiting"]] == [bid]
    mk(bw, bw.s1, title="Ikkinchi")


# ---------------------------------------------------------------- xavfsizlik va tarix

def test_results_and_state_idor(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s1, right=5)
    play(bw, bid, bw.s2, right=1)
    assert code_of(battles.results, bw.db, bw.s3, bid) == "not_found"
    assert code_of(battles.get_state, bw.db, bw.s3, bid) == "not_found"                # yopilgan Battle begonaga ko'rinmaydi
    assert code_of(battles.get_question, bw.db, bw.s3, bid) == "not_found"
    assert code_of(battles.get_state, bw.db, bw.s1, 99999) == "not_found"


def test_history_last_20_only_finished(bw):
    for i in range(22):
        bid = mk(bw, title=f"Battle {i}")
        go(bw, bid, [bw.s2])
        play(bw, bid, bw.s1, right=5)
        play(bw, bid, bw.s2, right=2)
        bw.db.execute("UPDATE battles SET finished_at=? WHERE id=?", (iso(i), bid))
    h = battles.history(bw.db, bw.s1)
    assert len(h) == 20 and h[0]["title"] == "Battle 21" and h[0]["rank"] == 1 and h[0]["players"] == 2 and h[0]["score"] == 500 and h[0]["question_count"] == 5
    assert all(k in h[0] for k in ("title", "finished_at", "players", "rank", "correct", "score", "game_mode"))
    h2 = battles.history(bw.db, bw.s2)
    assert h2[0]["rank"] == 2


def test_test_source_battle(bw):
    qids = [r[0] for r in bw.db.execute("SELECT id FROM questions ORDER BY id LIMIT 8")]
    now = "2026-01-01T00:00:00.000000Z"
    tid = bw.db.execute("INSERT INTO test_collections(title,status,is_public,created_by,created_at,updated_at) VALUES ('Ochiq','published',1,?,?,?)", (bw.f, now, now)).lastrowid
    for i, q in enumerate(qids, 1):
        bw.db.execute("INSERT INTO test_questions(test_id,question_id,position) VALUES (?,?,?)", (tid, q, i))
    assert code_of(battles.create_battle, bw.db, bw.s1, "Test jangi", "test", None, 999, 5, False, "accuracy", 5) == "validation"
    assert code_of(battles.create_battle, bw.db, bw.s1, "Test jangi", "test", None, tid, 10, False, "accuracy", 5) == "not_enough_questions"
    bid = battles.create_battle(bw.db, bw.s1, "Test jangi", "test", None, tid, 5, False, "accuracy", 5)["id"]
    go(bw, bid, [bw.s2])
    used = {r[0] for r in bw.db.execute("SELECT question_id FROM battle_questions WHERE battle_id=?", (bid,))}
    assert used <= set(qids) and len(used) == 5
    assert battles.get_state(bw.db, bw.s2, bid)["test_title"] == "Ochiq"


def test_afk_with_open_page_is_dropped(bw):
    """Sahifa ochiq (yurak urishi bor), lekin javob bermayapti: boshqalarni kutdirmaslik uchun yakunlanadi."""
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s2, right=5)
    battles.get_question(bw.db, bw.s1, bid)                      # s1 sahifasi ochiq, last_seen yangi
    bw.db.execute("UPDATE battles SET go_at=? WHERE id=?", (iso(-battles.ACTIVE_IDLE - 30), bid))
    assert code_of(battles.get_question, bw.db, bw.s1, bid) == "not_playing"   # yurak urishi bor, ammo javob yo'q -> yopiladi
    assert bw.db.execute("SELECT status FROM battles WHERE id=?", (bid,)).fetchone()[0] == "finished"
    r = battles.results(bw.db, bw.s2, bid)
    assert r["end_reason"] == "creator_inactive" and r["players"] == 2


def test_active_answering_player_is_not_dropped(bw):
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    play(bw, bid, bw.s1, right=2, stop=2)                        # yaqinda javob bergan
    bw.db.execute("UPDATE battles SET go_at=? WHERE id=?", (iso(-battles.ACTIVE_IDLE - 30), bid))
    battles.tick(bw.db, bid)
    st = bw.db.execute("SELECT status FROM battle_participants WHERE battle_id=? AND student_id=?", (bid, bw.s1)).fetchone()[0]
    assert st == "playing"


def test_purge_refuses_questions_used_in_battle(bw):
    from app.services import trash, content
    bid = mk(bw)
    go(bw, bid, [bw.s2])
    qid = bw.db.execute("SELECT question_id FROM battle_questions WHERE battle_id=? AND order_number=1", (bid,)).fetchone()[0]
    bw.db.execute("UPDATE questions SET deleted_at=?, status='archived' WHERE id=?", (iso(), qid))
    assert code_of(trash.purge_item, bw.db, bw.f, "question", qid) == "in_use"


def test_preload_questions_and_mark_served_flow(bw):
    """Savollar battle boshida bir yo'la (to'g'ri javobsiz) yuklanadi va keyingi savol mark_served orqali ochiladi."""
    bid = mk(bw, question_count=5)
    battles.join(bw.db, bw.s2, bid)
    battles.start(bw.db, bw.s1, bid)
    # Countdown paytida ham hamma savollar oldindan yuklanadi, lekin to'g'ri javob berilmaydi
    pack = battles.get_questions(bw.db, bw.s1, bid)
    assert len(pack["questions"]) == 5 and pack["starts_in_ms"] > 0 and pack["answered"] == 0
    assert all("correct" not in q for q in pack["questions"])
    # go_at o'tgach 1-savolga darhol javob berish mumkin (q_no=1 allaqachon belgilangan)
    bw.db.execute("UPDATE battles SET go_at=? WHERE id=?", (iso(-1), bid))
    r1 = battles.answer(bw.db, bw.s1, bid, 1, ["a"])
    assert r1["answered"] == 1
    # 2-savolni mijoz xotiradan ochganda mark_served chaqiriladi va javob qabul qilinadi
    assert battles.mark_served(bw.db, bw.s1, bid, 2)["ok"] is True
    r2 = battles.answer(bw.db, bw.s1, bid, 2, ["a"])
    assert r2["answered"] == 2
