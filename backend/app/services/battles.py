"""Student Battle — ko'p ishtirokchili viktorina.

Asosiy kafolatlar:
* Savollar Battle boshlanganda bir marta tanlanadi va MUZLATILADI: hamma bir xil savollarni, bir xil tartibda va variantlar ham bir xil
  tartibda oladi. To'g'ri javob klientga faqat o'sha savolga javob berilgandan keyin (faqat o'ziga) yuboriladi.
* Ball, to'g'ri/noto'g'ri soni, sarflangan vaqt va o'rin — hammasi serverda hisoblanadi. Javob vaqti ham server soati bilan
  (savol klientga topshirilgan paytdan javob kelgan paytgacha) o'lchanadi; klient yuborgan vaqtga ishonilmaydi.
* Har savolga BIR marta javob. Qayta yuborilgan (internet uzilgan, javob yetib kelmagan) bir xil javob xato bermaydi, avvalgi natijani qaytaradi.
* Yakuniy reyting va natijalar Battle butunlay tugamaguncha HECH KIMGA (o'ziga ham) ko'rsatilmaydi; tugatgan o'quvchining natijasi esa darhol saqlanadi.
* Bir o'quvchi bir vaqtda bitta faol Battle'da (lobby yoki o'yin): bazadagi UNIQUE indeks bilan kafolatlanadi.
* Nofaollik: kutish cho'zilmasligi uchun jim qolgan ishtirokchi avtomatik yakunlanadi, yaratuvchi jim qolsa Battle tugatiladi/bekor qilinadi.
"""
import json
import random
import sqlite3
from datetime import timedelta

from ..db import tx, utcnow
from ..errors import ServiceError
from . import achievements, exam, notify
from .common import from_iso, need

_rng = random.SystemRandom()

COUNTS = (5, 10, 15, 20, 30, 40)
MODES = ("accuracy", "kahoot")
MIN_PLAYERS, MAX_PLAYERS = 2, 50
SECONDS_PER_QUESTION = 30          # vaqtli rejimda umumiy taymer = savollar soni x 30 soniya; Kahoot'da tezlik oynasi ham shu
COUNTDOWN = 5                      # boshlash bosilgach hamma tayyorlanishi uchun soniyalar
LOBBY_IDLE = 90                    # lobbyda shuncha soniya jim bo'lgan ishtirokchi ro'yxatdan chiqariladi
CREATOR_LOBBY_IDLE = 180           # yaratuvchi lobbyda shuncha jim bo'lsa Battle bekor qilinadi
LOBBY_TTL = 30 * 60                # lobby ko'pi bilan 30 daqiqa turadi
START_FRESH = 45                   # boshlash paytida shuncha soniyadan beri ko'rinmagan ishtirokchi qo'shilmaydi
ACTIVE_IDLE = 120                  # o'yin paytida shuncha soniya jim bo'lgan ishtirokchi avtomatik yakunlanadi
# «Jim»: sahifa signal bermayapti YOKI sahifa ochiq, lekin shuncha soniya birorta savolga javob bermagan (AFK) — boshqalar kutib qolmasin
UNTIMED_TTL = 2 * 3600             # vaqtsiz Battle ko'pi bilan 2 soat
ACCURACY_POINT = 100
KAHOOT_BASE, KAHOOT_SPEED = 500, 500

REASON_DONE, REASON_TIME, REASON_IDLE, REASON_CREATOR, REASON_QUIT, REASON_TTL = "done", "time_expired", "inactive", "creator_inactive", "quit", "timeout"


def _now():
    return exam._now()


def _iso(dt):
    return exam._iso(dt)


def _ago(now, seconds: int) -> str:
    return _iso(now - timedelta(seconds=seconds))


# ----------------------------------------------------------------- yordamchilar

def _people(conn, ids) -> dict[int, dict]:
    ids = list(set(ids))
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    out = {}
    for r in conn.execute(
            f"SELECT s.user_id AS id,s.first_name,s.last_name,u.avatar_media_id AS av,"
            f" (SELECT g.name FROM group_members m JOIN groups g ON g.id=m.group_id WHERE m.student_id=s.user_id AND m.left_at IS NULL ORDER BY m.id DESC LIMIT 1) AS grp "
            f"FROM students s JOIN users u ON u.id=s.user_id WHERE s.user_id IN ({marks})", ids):
        out[r["id"]] = {"id": r["id"], "name": f"{r['first_name']} {(r['last_name'] or '')[:1]}.".strip(),
                        "avatar": f"/api/v1/media/{r['av']}" if r["av"] else None, "group": r["grp"]}
    return out


def _battle(conn, battle_id: int):
    b = conn.execute("SELECT * FROM battles WHERE id=?", (battle_id,)).fetchone()
    need(b, 404, "not_found", "Battle topilmadi.")
    return b


def _part(conn, battle_id: int, student_id: int):
    return conn.execute("SELECT * FROM battle_participants WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()


def _pool_ids(conn, source: str, category_ids, test_id) -> list[int]:
    """Battle uchun yaroqli savollar (nashr qilingan, rasmi yetishmaydiganlar va qayta ko'rib chiqilayotganlar chiqarilgan)."""
    where, args = ["q.status='published'", "q.needs_image=0", "q.review_required=0"], []
    if source == "test":
        sql = "SELECT q.id FROM test_questions tq JOIN questions q ON q.id=tq.question_id WHERE tq.test_id=? AND " + " AND ".join(where)
        return [r[0] for r in conn.execute(sql, (test_id, *args))]
    if category_ids:
        where.append(f"q.category_id IN ({','.join('?' * len(category_ids))})")
        args += list(category_ids)
    return [r[0] for r in conn.execute(f"SELECT q.id FROM questions q WHERE {' AND '.join(where)}", args)]


def _in_battle_error(conn, student_id: int) -> ServiceError:
    return ServiceError(409, "already_in_battle", "Siz boshqa Battle'dasiz. Avval uni yakunlang yoki undan chiqing.")


# ----------------------------------------------------------------- yaratish va lobby

def create_battle(conn, student_id: int, title: str, source: str, category_ids, test_id, question_count: int,
                  timed: bool, game_mode: str, max_players: int) -> dict:
    title = " ".join((title or "").split())
    need(3 <= len(title) <= 60, 422, "validation", "Battle nomi 3 dan 60 gacha belgi bo'lishi kerak.")
    need(source in ("bank", "test"), 422, "validation", "Test turi noto'g'ri.")
    need(question_count in COUNTS, 422, "validation", "Savollar soni 5, 10, 15, 20, 30 yoki 40 bo'lishi kerak.")
    need(game_mode in MODES, 422, "validation", "O'yin rejimi noto'g'ri.")
    need(isinstance(max_players, int) and MIN_PLAYERS <= max_players <= MAX_PLAYERS, 422, "validation",
         f"Ishtirokchilar soni {MIN_PLAYERS} dan {MAX_PLAYERS} gacha bo'lishi kerak.")
    cats = None
    if source == "bank":
        cats = sorted({int(c) for c in (category_ids or [])})
        if cats:
            have = {r[0] for r in conn.execute(f"SELECT id FROM question_categories WHERE status='active' AND id IN ({','.join('?' * len(cats))})", cats)}
            need(have == set(cats), 422, "validation", "Tanlangan mavzu topilmadi.")
        test_id = None
    else:
        t = conn.execute("SELECT id FROM test_collections WHERE id=? AND status='published' AND is_public=1", (test_id,)).fetchone()
        need(t, 422, "validation", "Tanlangan test topilmadi.")
    pool = len(_pool_ids(conn, source, cats, test_id))
    need(pool >= question_count, 409, "not_enough_questions",
         f"Tanlangan shartlar bo'yicha savol yetarli emas (kerak: {question_count}, mavjud: {pool}). Savollar sonini kamaytiring yoki ko'proq mavzu tanlang.")
    now = utcnow()
    try:
        with tx(conn):
            st = conn.execute("SELECT u.status FROM users u JOIN students s ON s.user_id=u.id WHERE u.id=?", (student_id,)).fetchone()
            need(st and st["status"] == "active", 403, "forbidden", "Akkaunt faol emas.")
            cur = conn.execute(
                "INSERT INTO battles(title,creator_id,source,category_ids,test_id,question_count,timed,game_mode,max_players,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (title, student_id, source, json.dumps(cats) if cats is not None else None, test_id, question_count, int(bool(timed)), game_mode, max_players, now))
            conn.execute("INSERT INTO battle_participants(battle_id,student_id,status,active,joined_at,last_seen_at) VALUES (?,?, 'joined',1,?,?)",
                         (cur.lastrowid, student_id, now, now))
            return {"id": cur.lastrowid}
    except sqlite3.IntegrityError:
        raise _in_battle_error(conn, student_id)


def join(conn, student_id: int, battle_id: int) -> dict:
    tick(conn, battle_id)
    now = utcnow()
    try:
        with tx(conn):
            b = _battle(conn, battle_id)
            mine = _part(conn, battle_id, student_id)
            if mine and mine["active"] and mine["status"] in ("joined", "playing"):
                return {"id": battle_id, "joined": True}
            need(b["status"] == "lobby", 409, "battle_started", "Bu Battle boshlangan yoki yopilgan, yangi ishtirokchi qo'shila olmaydi.")
            st = conn.execute("SELECT u.status FROM users u JOIN students s ON s.user_id=u.id WHERE u.id=?", (student_id,)).fetchone()
            need(st and st["status"] == "active", 403, "forbidden", "Akkaunt faol emas.")
            n = conn.execute("SELECT COUNT(*) FROM battle_participants WHERE battle_id=? AND active=1", (battle_id,)).fetchone()[0]
            need(n < b["max_players"], 409, "battle_full", "Bu Battle to'lgan.")
            if mine:
                conn.execute("UPDATE battle_participants SET status='joined',active=1,joined_at=?,last_seen_at=?,finished_at=NULL WHERE battle_id=? AND student_id=?",
                             (now, now, battle_id, student_id))
            else:
                conn.execute("INSERT INTO battle_participants(battle_id,student_id,status,active,joined_at,last_seen_at) VALUES (?,?, 'joined',1,?,?)",
                             (battle_id, student_id, now, now))
            return {"id": battle_id, "joined": True}
    except sqlite3.IntegrityError:
        raise _in_battle_error(conn, student_id)


def leave(conn, student_id: int, battle_id: int) -> dict:
    """Lobbyda: ro'yxatdan chiqish (yaratuvchi chiqsa Battle bekor bo'ladi). O'yin paytida: taslim bo'lish (natija shu paytgacha saqlanadi)."""
    tick(conn, battle_id)
    with tx(conn):
        b = _battle(conn, battle_id)
        p = _part(conn, battle_id, student_id)
        need(p and p["active"], 409, "not_in_battle", "Siz bu Battle'da ishtirok etmayapsiz.")
        if b["status"] == "lobby":
            if b["creator_id"] == student_id:
                _cancel(conn, b, "creator_left")
            else:
                conn.execute("UPDATE battle_participants SET status='left',active=0 WHERE battle_id=? AND student_id=?", (battle_id, student_id))
        elif b["status"] == "active" and p["status"] == "playing":
            _finalize_participant(conn, b, student_id, REASON_QUIT)
            _maybe_finish(conn, b)
    return {"left": True}


def _cancel(conn, b, reason: str) -> None:
    now = utcnow()
    others = [r[0] for r in conn.execute("SELECT student_id FROM battle_participants WHERE battle_id=? AND active=1 AND student_id!=?", (b["id"], b["creator_id"]))]
    conn.execute("UPDATE battles SET status='cancelled',end_reason=?,finished_at=? WHERE id=? AND status='lobby'", (reason, now, b["id"]))
    conn.execute("UPDATE battle_participants SET status='left',active=0 WHERE battle_id=? AND active=1", (b["id"],))
    if others:
        notify.push(conn, others, "Battle bekor qilindi", f"«{b['title']}» Battle'i bekor qilindi.")


def cancel(conn, student_id: int, battle_id: int) -> dict:
    with tx(conn):
        b = _battle(conn, battle_id)
        need(b["creator_id"] == student_id, 403, "forbidden", "Battle'ni faqat yaratuvchi bekor qila oladi.")
        need(b["status"] == "lobby", 409, "battle_started", "Boshlangan Battle'ni bekor qilib bo'lmaydi.")
        _cancel(conn, b, "creator_cancelled")
    return {"cancelled": True}


# ----------------------------------------------------------------- boshlash

def start(conn, student_id: int, battle_id: int) -> dict:
    tick(conn, battle_id)
    now_dt = _now()
    now = _iso(now_dt)
    with tx(conn):
        b = _battle(conn, battle_id)
        need(b["creator_id"] == student_id, 403, "forbidden", "Battle'ni faqat uni yaratgan o'quvchi boshlay oladi.")
        need(b["status"] == "lobby", 409, "battle_started", "Bu Battle allaqachon boshlangan yoki yopilgan.")
        # lobbyda ko'rinmay qolgan (sahifani yopgan) ishtirokchilar o'yinga olinmaydi — boshqalar ularni kutib qolmasligi uchun
        conn.execute("UPDATE battle_participants SET status='left',active=0 WHERE battle_id=? AND active=1 AND student_id!=? AND last_seen_at<?",
                     (battle_id, student_id, _ago(now_dt, START_FRESH)))
        players = [r[0] for r in conn.execute("SELECT student_id FROM battle_participants WHERE battle_id=? AND active=1 AND status='joined'", (battle_id,))]
        need(len(players) >= MIN_PLAYERS, 409, "not_enough_players", f"Boshlash uchun kamida {MIN_PLAYERS} nafar faol ishtirokchi kerak.")
        cats = json.loads(b["category_ids"]) if b["category_ids"] else None
        pool = _pool_ids(conn, b["source"], cats, b["test_id"])
        need(len(pool) >= b["question_count"], 409, "not_enough_questions", "Savollar bazasida yetarli savol qolmadi.")
        qids = _rng.sample(pool, b["question_count"])
        for i, qid in enumerate(qids, 1):
            c = json.loads(conn.execute("SELECT content FROM questions WHERE id=?", (qid,)).fetchone()[0])
            _rng.shuffle(c["options"])       # variantlar tartibi ham hamma uchun bir xil
            conn.execute("INSERT INTO battle_questions(battle_id,order_number,question_id,content) VALUES (?,?,?,?)",
                         (battle_id, i, qid, json.dumps(c, ensure_ascii=False)))
        go = now_dt + timedelta(seconds=COUNTDOWN)
        deadline = _iso(go + timedelta(seconds=b["question_count"] * SECONDS_PER_QUESTION)) if b["timed"] else None
        conn.execute("UPDATE battles SET status='active',started_at=?,go_at=?,deadline_at=? WHERE id=?", (now, _iso(go), deadline, battle_id))
        conn.execute("UPDATE battle_participants SET status='playing',last_seen_at=?,q_no=0,q_served_at=NULL WHERE battle_id=? AND active=1", (now, battle_id))
    return {"started": True, "players": len(players)}


# ----------------------------------------------------------------- nofaollik, muddat va yakunlash

# oxirgi javob vaqti (yo'q bo'lsa — o'yin boshlangan payt); Battle parametri sifatida go_at ikkinchi `?` ga beriladi
_PROGRESS = ("MAX(COALESCE((SELECT MAX(a.answered_at) FROM battle_answers a WHERE a.battle_id=p.battle_id AND a.student_id=p.student_id), ''), ?)")


def _due(conn, b, now) -> bool:
    """Yozuv tranzaksiyasini keraksiz ochmaslik uchun arzon (faqat o'qish) tekshiruv."""
    n = _iso(now)
    if b["status"] == "lobby":
        if b["created_at"] < _ago(now, LOBBY_TTL):
            return True
        return conn.execute("SELECT 1 FROM battle_participants WHERE battle_id=? AND active=1 AND last_seen_at<? LIMIT 1",
                            (b["id"], _ago(now, LOBBY_IDLE))).fetchone() is not None
    if b["timed"] and b["deadline_at"] and b["deadline_at"] <= n:
        return True
    if not b["timed"] and b["go_at"] and b["go_at"] < _ago(now, UNTIMED_TTL):
        return True
    cut = _ago(now, ACTIVE_IDLE)
    if conn.execute(f"SELECT 1 FROM battle_participants p WHERE p.battle_id=? AND p.status='playing' AND (p.last_seen_at<? OR {_PROGRESS}<?) LIMIT 1",
                    (b["id"], cut, b["go_at"] or "", cut)).fetchone():
        return True
    return conn.execute("SELECT 1 FROM battle_participants WHERE battle_id=? AND status='playing' LIMIT 1", (b["id"],)).fetchone() is None


def tick(conn, battle_id: int | None = None) -> int:
    """Muddat va nofaollik qoidalarini qo'llaydi. Bir necha marta chaqirilsa zarar yo'q (har safar holat qayta o'qiladi)."""
    now = _now()
    if battle_id:
        rows = conn.execute("SELECT * FROM battles WHERE id=? AND status IN ('lobby','active')", (battle_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM battles WHERE status IN ('lobby','active')").fetchall()
    done = 0
    for r in rows:
        if not _due(conn, r, now):
            continue
        with tx(conn):
            b = conn.execute("SELECT * FROM battles WHERE id=?", (r["id"],)).fetchone()
            if b["status"] == "lobby":
                _tick_lobby(conn, b, now)
            elif b["status"] == "active":
                _tick_active(conn, b, now)
        done += 1
    return done


def _tick_lobby(conn, b, now) -> None:
    creator = _part(conn, b["id"], b["creator_id"])
    if b["created_at"] < _ago(now, LOBBY_TTL):
        return _cancel(conn, b, "expired")
    if not creator or not creator["active"] or creator["last_seen_at"] < _ago(now, CREATOR_LOBBY_IDLE):
        return _cancel(conn, b, "creator_inactive")
    conn.execute("UPDATE battle_participants SET status='left',active=0 WHERE battle_id=? AND active=1 AND student_id!=? AND last_seen_at<?",
                 (b["id"], b["creator_id"], _ago(now, LOBBY_IDLE)))


def _tick_active(conn, b, now) -> None:
    n = _iso(now)
    playing = conn.execute(f"SELECT p.student_id, p.last_seen_at, {_PROGRESS} AS progress_at FROM battle_participants p WHERE p.battle_id=? AND p.status='playing'",
                           (b["go_at"] or "", b["id"])).fetchall()
    end_reason = None
    if b["timed"] and b["deadline_at"] and b["deadline_at"] <= n:
        for p in playing:
            _finalize_participant(conn, b, p["student_id"], REASON_TIME)
        end_reason = REASON_TIME
    elif not b["timed"] and b["go_at"] and b["go_at"] < _ago(now, UNTIMED_TTL):
        for p in playing:
            _finalize_participant(conn, b, p["student_id"], REASON_TTL)
        end_reason = REASON_TTL
    else:
        cut = _ago(now, ACTIVE_IDLE)
        stale = [p for p in playing if p["last_seen_at"] < cut or p["progress_at"] < cut]
        if any(p["student_id"] == b["creator_id"] for p in stale):
            # yaratuvchi jim qoldi: Battle tugatiladi, hech kim uni kutib qolmaydi (hozirgi natijalar saqlanadi)
            for p in playing:
                _finalize_participant(conn, b, p["student_id"], REASON_IDLE if p["student_id"] == b["creator_id"] else REASON_CREATOR)
            end_reason = REASON_CREATOR
        else:
            for p in stale:
                _finalize_participant(conn, b, p["student_id"], REASON_IDLE)
    _maybe_finish(conn, conn.execute("SELECT * FROM battles WHERE id=?", (b["id"],)).fetchone(), end_reason)


def _finalize_participant(conn, b, student_id: int, reason: str) -> None:
    """Tranzaksiya ichida. Ishtirokchi natijasini hisoblab SAQLAYDI (reyting hali ochilmaydi). Qayta chaqirilsa zarar yo'q."""
    p = _part(conn, b["id"], student_id)
    if not p or p["status"] != "playing":
        return
    rows = conn.execute("SELECT is_correct,points,answered_at FROM battle_answers WHERE battle_id=? AND student_id=? ORDER BY order_number", (b["id"], student_id)).fetchall()
    total = b["question_count"]
    answered = len(rows)
    correct = sum(r["is_correct"] for r in rows)
    score = sum(r["points"] for r in rows)
    go = from_iso(b["go_at"])
    if answered == total:
        end = from_iso(rows[-1]["answered_at"])
    elif reason == REASON_TIME and b["deadline_at"]:
        end = from_iso(b["deadline_at"])
    else:
        end = from_iso(rows[-1]["answered_at"]) if rows else go
    total_ms = max(0, int((end - go).total_seconds() * 1000))
    now = utcnow()
    conn.execute("INSERT OR IGNORE INTO battle_results(battle_id,student_id,correct,wrong,unanswered,score,total_ms,reason,finished_at) VALUES (?,?,?,?,?,?,?,?,?)",
                 (b["id"], student_id, correct, answered - correct, total - answered, score, total_ms, reason, now))
    conn.execute("UPDATE battle_participants SET status=?,active=0,finished_at=? WHERE battle_id=? AND student_id=?",
                 ("dropped" if reason in (REASON_IDLE, REASON_TTL) else "finished", now, b["id"], student_id))


def _rank_key(mode: str):
    if mode == "kahoot":
        return lambda r: (-r["score"], -r["correct"], r["total_ms"])
    return lambda r: (-r["correct"], r["total_ms"], -r["score"])


def _maybe_finish(conn, b, reason: str | None = None) -> bool:
    if b["status"] != "active":
        return False
    if conn.execute("SELECT 1 FROM battle_participants WHERE battle_id=? AND status='playing' LIMIT 1", (b["id"],)).fetchone():
        return False
    rows = conn.execute("SELECT * FROM battle_results WHERE battle_id=?", (b["id"],)).fetchall()
    key = _rank_key(b["game_mode"])
    rows = sorted(rows, key=key)
    rank, prev = 0, None
    for i, r in enumerate(rows, 1):
        k = key(r)
        if k != prev:
            rank, prev = i, k
        conn.execute("UPDATE battle_results SET rank=? WHERE battle_id=? AND student_id=?", (rank, b["id"], r["student_id"]))
    conn.execute("UPDATE battles SET status='finished',end_reason=?,finished_at=? WHERE id=? AND status='active'", (reason or "completed", utcnow(), b["id"]))
    for i, r in enumerate(rows):
        achievements.on_event(conn, r["student_id"], top10=(i == 0))     # g'alaba medali
    notify.push(conn, [r["student_id"] for r in rows], "Battle yakunlandi", f"«{b['title']}» natijalari tayyor. Natijalarni Battle sahifasida ko'ring.")
    return True


# ----------------------------------------------------------------- o'yin: savol va javob

def _touch(conn, battle_id: int, student_id: int, now_dt=None) -> None:
    now_dt = now_dt or _now()
    conn.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=? AND active=1 AND last_seen_at<?",
                 (_iso(now_dt), battle_id, student_id, _ago(now_dt, 2)))


def _remaining(b, now_dt):
    if not (b["timed"] and b["deadline_at"]):
        return None
    return max(0, int((from_iso(b["deadline_at"]) - now_dt).total_seconds()))


def _public_question(row, order: int, total: int) -> dict:
    c = json.loads(row["content"])
    return {"order_number": order, "total": total, "text": c["text"], "media": c.get("media"),
            "needs_image": bool(c.get("needs_image") and not c.get("media")),
            "options": c["options"], "multi": len(c["correct"]) > 1}     # to'g'ri javob YO'Q


def get_question(conn, student_id: int, battle_id: int) -> dict:
    """Joriy (javobsiz) savolni topshiradi va uning javob vaqti hisobini boshlaydi. Sahifa yangilansa hisob qayta boshlanmaydi."""
    tick(conn, battle_id)
    now_dt = _now()
    with tx(conn):
        b = _battle(conn, battle_id)
        p = _part(conn, battle_id, student_id)
        need(p and p["status"] in ("playing", "finished", "dropped"), 404, "not_found", "Battle topilmadi.")
        need(b["status"] == "active" and p["status"] == "playing", 409, "not_playing", "Siz bu Battle'ni yakunlagansiz yoki u yopilgan.")
        _touch(conn, battle_id, student_id, now_dt)
        if _iso(now_dt) < b["go_at"]:
            return {"starts_in": max(1, int((from_iso(b["go_at"]) - now_dt).total_seconds() + 0.999)), "remaining_seconds": _remaining(b, now_dt)}
        answered = conn.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()[0]
        nxt = answered + 1
        q = conn.execute("SELECT * FROM battle_questions WHERE battle_id=? AND order_number=?", (battle_id, nxt)).fetchone()
        need(q, 409, "not_playing", "Savollar tugagan.")
        if p["q_no"] != nxt:
            conn.execute("UPDATE battle_participants SET q_no=?,q_served_at=? WHERE battle_id=? AND student_id=?", (nxt, _iso(now_dt), battle_id, student_id))
            elapsed = 0
        else:
            elapsed = int((now_dt - from_iso(p["q_served_at"])).total_seconds() * 1000)
        d = _public_question(q, nxt, b["question_count"])
        d.update({"answered": answered, "elapsed_ms": max(0, elapsed), "remaining_seconds": _remaining(b, now_dt), "window_ms": SECONDS_PER_QUESTION * 1000})
        return d


def _active_player(conn, b, p, battle_id: int, student_id: int, now_dt):
    need(p and p["status"] in ("playing", "finished", "dropped"), 404, "not_found", "Battle topilmadi.")
    need(b["status"] == "active" and p["status"] == "playing", 409, "not_playing", "Siz bu Battle'ni yakunlagansiz yoki u yopilgan.")
    _touch(conn, battle_id, student_id, now_dt)


def get_questions(conn, student_id: int, battle_id: int) -> dict:
    """Barcha savollarni (to'g'ri javobsiz) bir yo'la beradi: mijoz ularni xotiraga oldindan yuklaydi, shuning uchun
    sekin internet savollar orasida kechikish yaratmaydi va hamma bir vaqtda (go_at) boshlaydi. Birinchi savol vaqti go_at dan hisoblanadi."""
    tick(conn, battle_id)
    now_dt = _now()
    with tx(conn):
        b = _battle(conn, battle_id)
        p = _part(conn, battle_id, student_id)
        _active_player(conn, b, p, battle_id, student_id, now_dt)
        rows = conn.execute("SELECT * FROM battle_questions WHERE battle_id=? ORDER BY order_number", (battle_id,)).fetchall()
        total = b["question_count"]
        answered = conn.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()[0]
        nxt = answered + 1
        elapsed = 0
        if nxt <= total:
            if p["q_no"] != nxt:
                served = b["go_at"] if (nxt == 1 and b["go_at"]) else _iso(now_dt)
                conn.execute("UPDATE battle_participants SET q_no=?,q_served_at=? WHERE battle_id=? AND student_id=?", (nxt, served, battle_id, student_id))
            else:
                served = p["q_served_at"]
            elapsed = max(0, int((now_dt - from_iso(served)).total_seconds() * 1000))
        starts_in_ms = max(0, int((from_iso(b["go_at"]) - now_dt).total_seconds() * 1000)) if b["go_at"] and _iso(now_dt) < b["go_at"] else 0
        starts_in = (starts_in_ms + 999) // 1000 if starts_in_ms else 0
        return {"questions": [_public_question(r, r["order_number"], total) for r in rows], "answered": answered, "total": total,
                "starts_in": starts_in, "starts_in_ms": starts_in_ms, "elapsed_ms": elapsed, "remaining_seconds": _remaining(b, now_dt), "window_ms": SECONDS_PER_QUESTION * 1000}


def mark_served(conn, student_id: int, battle_id: int, order_number: int) -> dict:
    """Mijoz keyingi (xotiradagi) savolni ko'rsatganini bildiradi: javob vaqti hisobi shundan boshlanadi. Takroriy chaqiruv zarar qilmaydi."""
    now_dt = _now()
    with tx(conn):
        b = _battle(conn, battle_id)
        p = _part(conn, battle_id, student_id)
        _active_player(conn, b, p, battle_id, student_id, now_dt)
        answered = conn.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()[0]
        if order_number == answered + 1 and order_number <= b["question_count"] and p["q_no"] != order_number:
            served = b["go_at"] if (order_number == 1 and b["go_at"]) else _iso(now_dt)
            conn.execute("UPDATE battle_participants SET q_no=?,q_served_at=? WHERE battle_id=? AND student_id=?", (order_number, served, battle_id, student_id))
    return {"ok": True}

def _points(mode: str, ok: bool, ms: int) -> int:
    if not ok:
        return 0
    if mode == "kahoot":
        return KAHOOT_BASE + round(KAHOOT_SPEED * max(0.0, 1 - ms / (SECONDS_PER_QUESTION * 1000)))
    return ACCURACY_POINT


def answer(conn, student_id: int, battle_id: int, order_number: int, selected: list) -> dict:
    need(isinstance(selected, list) and selected, 422, "validation", "Variant tanlanmadi.")
    tick(conn, battle_id)
    expired = False
    result: dict = {}
    now_dt = _now()
    with tx(conn):
        b = _battle(conn, battle_id)
        p = _part(conn, battle_id, student_id)
        need(p and p["status"] != "left", 404, "not_found", "Battle topilmadi.")
        prev = conn.execute("SELECT * FROM battle_answers WHERE battle_id=? AND student_id=? AND order_number=?", (battle_id, student_id, order_number)).fetchone()
        q = conn.execute("SELECT * FROM battle_questions WHERE battle_id=? AND order_number=?", (battle_id, order_number)).fetchone()
        need(q, 404, "not_found", "Savol topilmadi.")
        c = json.loads(q["content"])
        sel = [str(s) for s in selected]
        if prev:       # internet uzilib qayta yuborilgan javob: avvalgisini qaytaramiz (ikki marta hisoblanmaydi)
            need(set(json.loads(prev["selected"])) == set(sel), 409, "already_answered", "Bu savolga javob berilgan.")
            answered = conn.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()[0]
            return {"order_number": order_number, "is_correct": bool(prev["is_correct"]), "correct": c["correct"], "explanation": c.get("explanation", ""),
                    "points": prev["points"], "answered": answered, "finished": answered >= b["question_count"], "duplicate": True}
        timed_out = bool(b["timed"] and b["deadline_at"] and b["deadline_at"] <= _iso(now_dt))
        closed = not (b["status"] == "active" and p["status"] == "playing")
        if closed and timed_out and p["status"] in ("finished", "dropped"):
            expired = True       # vaqt tugagani uchun (sweeper yoki oldingi so'rov) allaqachon yakunlangan
        else:
            need(not closed, 409, "not_playing", "Battle yakunlangan yoki siz uni tugatgansiz.")
            need(b["go_at"] and _iso(now_dt) >= b["go_at"], 409, "not_started", "Battle hali boshlanmadi.")
        if expired:
            pass
        elif timed_out:
            _finalize_participant(conn, b, student_id, REASON_TIME)
            _maybe_finish(conn, b, REASON_TIME)
            expired = True
        else:
            answered = conn.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()[0]
            need(order_number == answered + 1, 409, "out_of_order", "Savollar tartibi buzildi. Sahifani yangilang.")
            need(p["q_no"] == order_number and p["q_served_at"], 409, "not_served", "Savol hali ko'rsatilmagan. Sahifani yangilang.")
            need({o["key"] for o in c["options"]} >= set(sel) and len(set(sel)) == len(sel), 422, "validation", "Noto'g'ri variant tanlandi.")
            ms = min(3_600_000, max(0, int((now_dt - from_iso(p["q_served_at"])).total_seconds() * 1000)))   # faqat server soati
            ok = set(sel) == set(c["correct"])
            pts = _points(b["game_mode"], ok, ms)
            conn.execute("INSERT INTO battle_answers(battle_id,student_id,order_number,selected,is_correct,points,response_ms,answered_at) VALUES (?,?,?,?,?,?,?,?)",
                         (battle_id, student_id, order_number, json.dumps(sel), int(ok), pts, ms, _iso(now_dt)))
            conn.execute("UPDATE battle_participants SET last_seen_at=? WHERE battle_id=? AND student_id=?", (_iso(now_dt), battle_id, student_id))
            done = order_number >= b["question_count"]
            if done:
                _finalize_participant(conn, b, student_id, REASON_DONE)
                _maybe_finish(conn, b)
            result = {"order_number": order_number, "is_correct": ok, "correct": c["correct"], "explanation": c.get("explanation", ""),
                      "points": pts, "answered": order_number, "finished": done}
    if expired:
        raise ServiceError(409, "time_expired", "Vaqt tugadi. Javoblaringiz saqlandi, natijangiz hisoblandi.")
    return result


# ----------------------------------------------------------------- ko'rish

def _settings(conn, b) -> dict:
    cats = []
    if b["category_ids"]:
        ids = json.loads(b["category_ids"])
        if ids:
            cats = [r[0] for r in conn.execute(f"SELECT name FROM question_categories WHERE id IN ({','.join('?' * len(ids))}) ORDER BY id", ids)]
    test_title = None
    if b["source"] == "test" and b["test_id"]:
        r = conn.execute("SELECT title FROM test_collections WHERE id=?", (b["test_id"],)).fetchone()
        test_title = r[0] if r else None
    return {"source": b["source"], "categories": cats, "test_title": test_title, "question_count": b["question_count"], "timed": bool(b["timed"]),
            "game_mode": b["game_mode"], "max_players": b["max_players"],
            "time_limit_seconds": b["question_count"] * SECONDS_PER_QUESTION if b["timed"] else None}


def list_open(conn, student_id: int) -> dict:
    tick(conn)
    lobbies = conn.execute(
        "SELECT b.*, (SELECT COUNT(*) FROM battle_participants p WHERE p.battle_id=b.id AND p.active=1) AS players FROM battles b "
        "WHERE b.status='lobby' ORDER BY b.id DESC LIMIT 50").fetchall()
    people = _people(conn, [b["creator_id"] for b in lobbies])
    mine = conn.execute("SELECT b.id,b.title,b.status,p.status AS pstatus FROM battle_participants p JOIN battles b ON b.id=p.battle_id "
                        "WHERE p.student_id=? AND p.active=1", (student_id,)).fetchone()
    waiting = conn.execute("SELECT b.id,b.title FROM battle_participants p JOIN battles b ON b.id=p.battle_id "
                           "WHERE p.student_id=? AND p.active=0 AND p.status IN ('finished','dropped') AND b.status='active' ORDER BY b.id DESC", (student_id,)).fetchall()
    items = []
    for b in lobbies:
        d = {"id": b["id"], "title": b["title"], "creator": people.get(b["creator_id"]), "players": b["players"], "created_at": b["created_at"],
             "joined": False, **_settings(conn, b)}
        d["joinable"] = b["players"] < b["max_players"]
        items.append(d)
    my_ids = {r[0] for r in conn.execute("SELECT battle_id FROM battle_participants WHERE student_id=? AND active=1", (student_id,))}
    for d in items:
        d["joined"] = d["id"] in my_ids
    return {"items": items, "mine": dict(mine) if mine else None, "waiting": [dict(w) for w in waiting]}


def get_state(conn, student_id: int, battle_id: int) -> dict:
    tick(conn, battle_id)
    b = _battle(conn, battle_id)
    p = _part(conn, battle_id, student_id)
    now_dt = _now()
    member = bool(p and p["status"] != "left")
    need(b["status"] == "lobby" or member, 404, "not_found", "Battle topilmadi.")   # lobby — hammaga; boshlangan/yopilgan Battle faqat ishtirokchilarga
    if p and p["active"]:
        _touch(conn, battle_id, student_id, now_dt)
    parts = conn.execute("SELECT student_id,status FROM battle_participants WHERE battle_id=? AND status!='left' ORDER BY joined_at,student_id", (battle_id,)).fetchall()
    people = _people(conn, [x["student_id"] for x in parts] + [b["creator_id"]])
    plist = []
    for x in parts:
        pub = people.get(x["student_id"]) or {"id": x["student_id"], "name": "?", "avatar": None, "group": None}
        st = "joined" if x["status"] == "joined" else ("playing" if x["status"] == "playing" else "finished")   # natijasiz: faqat «yakunladi/o'ynayapti»
        plist.append({**pub, "state": st, "is_creator": x["student_id"] == b["creator_id"], "me": x["student_id"] == student_id})
    n_active = sum(1 for x in parts if x["status"] in ("joined", "playing"))
    finished = sum(1 for x in parts if x["status"] in ("finished", "dropped"))
    d = {"id": b["id"], "title": b["title"], "status": b["status"], "end_reason": b["end_reason"], "created_at": b["created_at"],
         "creator": people.get(b["creator_id"]), "is_creator": b["creator_id"] == student_id, "participants": plist,
         "players": n_active if b["status"] == "lobby" else len(parts), "finished_players": finished, "min_players": MIN_PLAYERS, **_settings(conn, b)}
    my = None
    if member:
        my = {"status": p["status"]}
        if b["status"] == "active":
            answered = conn.execute("SELECT COUNT(*) FROM battle_answers WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()[0]
            my.update({"answered": answered, "go_in": max(0, int((from_iso(b["go_at"]) - now_dt).total_seconds() + 0.999)) if _iso(now_dt) < b["go_at"] else 0,
                       "remaining_seconds": _remaining(b, now_dt), "playing": p["status"] == "playing", "waiting": p["status"] in ("finished", "dropped")})
    d["me"] = my
    d["joinable"] = b["status"] == "lobby" and not member and n_active < b["max_players"]
    d["can_start"] = b["status"] == "lobby" and b["creator_id"] == student_id and n_active >= MIN_PLAYERS
    return d


# ----------------------------------------------------------------- natijalar va tarix

def results(conn, student_id: int, battle_id: int) -> dict:
    tick(conn, battle_id)
    b = _battle(conn, battle_id)
    mine = conn.execute("SELECT 1 FROM battle_results WHERE battle_id=? AND student_id=?", (battle_id, student_id)).fetchone()
    need(mine, 404, "not_found", "Battle topilmadi.")
    need(b["status"] == "finished", 409, "not_finished", "Battle davom etmoqda. Boshqa ishtirokchilar yakunlashini kuting.")
    rows = conn.execute("SELECT * FROM battle_results WHERE battle_id=? ORDER BY rank,total_ms,student_id", (battle_id,)).fetchall()
    people = _people(conn, [r["student_id"] for r in rows])
    items = []
    for r in rows:
        pub = people.get(r["student_id"]) or {"id": r["student_id"], "name": "?", "avatar": None, "group": None}
        items.append({**pub, "rank": r["rank"], "correct": r["correct"], "wrong": r["wrong"], "unanswered": r["unanswered"], "score": r["score"],
                      "total_ms": r["total_ms"], "reason": r["reason"], "me": r["student_id"] == student_id})
    me = next((x for x in items if x["me"]), None)
    return {"id": b["id"], "title": b["title"], "status": "finished", "game_mode": b["game_mode"], "question_count": b["question_count"], "timed": bool(b["timed"]),
            "finished_at": b["finished_at"], "started_at": b["started_at"], "end_reason": b["end_reason"], "players": len(items), "items": items, "me": me,
            "settings": _settings(conn, b)}


def history(conn, student_id: int, limit: int = 20) -> list[dict]:
    limit = max(1, min(int(limit or 20), 20))
    return [dict(r) for r in conn.execute(
        "SELECT b.id,b.title,b.game_mode,b.question_count,b.finished_at,r.rank,r.correct,r.wrong,r.unanswered,r.score,r.total_ms,"
        " (SELECT COUNT(*) FROM battle_results x WHERE x.battle_id=b.id) AS players "
        "FROM battle_results r JOIN battles b ON b.id=r.battle_id WHERE r.student_id=? AND b.status='finished' "
        "ORDER BY b.finished_at DESC, b.id DESC LIMIT ?", (student_id, limit))]
