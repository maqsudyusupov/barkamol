"""O'quvchilar profili, qidiruv (faqat ism/familiya) va do'stlik.
Maxfiylik: username va telefon boshqalarga HECH QACHON ko'rsatilmaydi; tug'ilgan sana — o'quvchi o'zi ruxsat bergandagina."""
from datetime import timedelta

from ..db import tx, utcnow
from . import achievements, notify, points, usage
from .common import need, today
from . import learning, profile as profile_svc

SEARCH_MIN, SEARCH_LIMIT = 2, 20
MAX_PENDING_OUT = 30
RESEND_AFTER_DECLINE_DAYS = 3
_APOS = dict.fromkeys(map(ord, "'‘’ʻʼ`´"), None)


def _norm(s: str) -> str:
    return (s or "").casefold().translate(_APOS).strip()


def _student(conn, uid: int):
    """Faol o'quvchi (bloklangan/arxivlangan ko'rinmaydi)."""
    r = conn.execute("SELECT s.user_id,s.first_name,s.last_name,s.birth_date,s.show_birth_date,s.show_presence,s.course_start_date,u.avatar_media_id AS av,u.created_at "
                     "FROM students s JOIN users u ON u.id=s.user_id WHERE s.user_id=? AND u.status='active'", (uid,)).fetchone()
    need(r, 404, "not_found", "O'quvchi topilmadi.")
    return r


def _group_name(conn, uid: int):
    r = conn.execute("SELECT g.name FROM group_members m JOIN groups g ON g.id=m.group_id WHERE m.student_id=? AND m.left_at IS NULL "
                     "AND g.deleted_at IS NULL ORDER BY m.rowid DESC LIMIT 1", (uid,)).fetchone()
    return r[0] if r else None


def _pair(a: int, b: int):
    return (a, b) if a < b else (b, a)


def _friendship(conn, a: int, b: int):
    pa, pb = _pair(a, b)
    return conn.execute("SELECT * FROM friendships WHERE pair_a=? AND pair_b=?", (pa, pb)).fetchone()


def relation(conn, me: int, other: int) -> dict:
    if me == other:
        return {"status": "self"}
    f = _friendship(conn, me, other)
    if not f:
        return {"status": "none"}
    if f["status"] == "accepted":
        return {"status": "friends", "id": f["id"]}
    if f["status"] == "pending":
        return {"status": "pending_out" if f["requester_id"] == me else "pending_in", "id": f["id"]}
    return {"status": "none"}   # rad etilgan: tashqariga oddiy holat sifatida ko'rinadi


def _card(conn, r) -> dict:
    return {"id": r["user_id"], "first_name": r["first_name"], "last_name": r["last_name"],
            "avatar": profile_svc.avatar_url(r["av"]), "group": _group_name(conn, r["user_id"]), **usage.presence_of(conn, r["user_id"])}


# ----------------------------------------------------------------- qidiruv

def search(conn, me: int, q: str) -> dict:
    """Faqat ism va familiya bo'yicha (username, telefon, sana bo'yicha EMAS). Apostrof/registr farqi hisobga olinmaydi."""
    toks = [t for t in _norm(q).split() if t]
    need(toks and sum(len(t) for t in toks) >= SEARCH_MIN, 422, "validation", f"Kamida {SEARCH_MIN} ta harf kiriting.")
    need(len(toks) <= 4 and len(q) <= 60, 422, "validation", "Qidiruv juda uzun.")
    rows = conn.execute("SELECT s.user_id,s.first_name,s.last_name,u.avatar_media_id AS av FROM students s JOIN users u ON u.id=s.user_id "
                        "WHERE u.status='active' AND s.user_id!=?", (me,)).fetchall()
    hits = []
    for r in rows:
        fn, ln = _norm(r["first_name"]), _norm(r["last_name"])
        words = fn.split() + ln.split()
        if not all(any(w.startswith(t) for w in words) or t in fn or t in ln for t in toks):
            continue
        # tartib: so'z boshidan mos kelganlar oldin, keyin alifbo
        score = sum(1 for t in toks if any(w.startswith(t) for w in words))
        hits.append((-score, ln, fn, r))
    hits.sort(key=lambda x: x[:3])
    items = []
    for _, _, _, r in hits[:SEARCH_LIMIT]:
        c = _card(conn, r)
        c["relation"] = relation(conn, me, r["user_id"])
        items.append(c)
    return {"items": items, "more": len(hits) > SEARCH_LIMIT}


# ----------------------------------------------------------------- profil

def _stats(conn, uid: int) -> dict:
    t = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(score),0) correct, COALESCE(AVG(100.0*score/NULLIF(total,0)),0) avg FROM test_attempts "
                     "WHERE student_id=? AND status='scored'", (uid,)).fetchone()
    ex = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(passed),0) ok FROM test_attempts WHERE student_id=? AND status='scored' AND kind='exam'", (uid,)).fetchone()
    st = learning.streak(conn, uid)
    bt = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN r.rank=1 AND (SELECT COUNT(*) FROM battle_results r2 WHERE r2.battle_id=r.battle_id)>=2 THEN 1 ELSE 0 END),0) won "
                      "FROM battle_results r JOIN battles b ON b.id=r.battle_id WHERE r.student_id=? AND b.status='finished'", (uid,)).fetchone()
    ids = points.student_ids(conn, "all")
    rt = points.ratings(conn, ids)
    mine = rt.get(uid, {}).get("score", 0)
    rank = None
    if mine > 0:
        rank = 1 + sum(1 for s in ids if rt.get(s, {}).get("score", 0) > mine)
    return {"tests": t["n"], "correct_answers": t["correct"], "average_percent": round(t["avg"]),
            "exams": ex["n"], "exams_passed": ex["ok"],
            "streak": st["current"], "best_streak": st["best"],
            "mistakes_fixed": conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='mastered'", (uid,)).fetchone()[0],
            "points_all": mine, "points_week": points.points_of(conn, uid, "week"), "rank": rank, "ranked_total": sum(1 for s in ids if rt.get(s, {}).get("score", 0) > 0),
            "battles": bt["n"], "battles_won": bt["won"],
            "friends": len(achievements.friend_ids(conn, uid)), "active_days": achievements.active_days(conn, uid)}


def get_profile(conn, viewer: int, uid: int) -> dict:
    r = _student(conn, uid)
    me = viewer == uid
    if me:
        with tx(conn):
            achievements.ensure_init(conn, uid)
            achievements.evaluate(conn, uid)
    d = _card(conn, r)
    d.update({"is_me": me, "relation": relation(conn, viewer, uid), "member_since": (r["created_at"] or "")[:10],
              "course_start_date": r["course_start_date"] if me else None,
              "show_birth_date": bool(r["show_birth_date"]) if me else None,
              "show_online": bool(r["show_presence"]) if me else None,
              "birth_date": r["birth_date"] if (me or r["show_birth_date"]) else None})
    if me:
        d["username"] = conn.execute("SELECT username FROM users WHERE id=?", (uid,)).fetchone()[0]   # faqat o'ziga
    d["stats"] = _stats(conn, uid)
    d["medals"] = achievements.my_medals(conn, uid) if me else achievements.summary_of(conn, uid)
    d["recent_medals"] = achievements.recent(conn, uid, 6)
    return d


def set_privacy(conn, uid: int, show_birth_date: bool | None = None, show_online: bool | None = None) -> dict:
    _student(conn, uid)
    with tx(conn):
        if show_birth_date is not None:
            conn.execute("UPDATE students SET show_birth_date=?,updated_at=? WHERE user_id=?", (int(bool(show_birth_date)), utcnow(), uid))
        if show_online is not None:
            conn.execute("UPDATE students SET show_presence=?,updated_at=? WHERE user_id=?", (int(bool(show_online)), utcnow(), uid))
    r = conn.execute("SELECT show_birth_date, show_presence FROM students WHERE user_id=?", (uid,)).fetchone()
    return {"show_birth_date": bool(r["show_birth_date"]), "show_online": bool(r["show_presence"])}


# ----------------------------------------------------------------- do'stlik

def _name(r) -> str:
    return f"{r['first_name']} {r['last_name']}"


def send_request(conn, me: int, other: int) -> dict:
    need(me != other, 422, "validation", "O'zingizga so'rov yubora olmaysiz.")
    sender, target = _student(conn, me), _student(conn, other)
    with tx(conn):
        f = _friendship(conn, me, other)
        pa, pb = _pair(me, other)
        now = utcnow()
        if f:
            need(f["status"] != "accepted", 409, "conflict", "Siz allaqachon do'stsiz.")
            if f["status"] == "pending":
                need(f["requester_id"] != me, 409, "conflict", "So'rov allaqachon yuborilgan.")
                return _accept(conn, f, me)     # ikkalasi ham so'rov yuborgan: avtomatik do'st bo'lishadi
            if f["requester_id"] == me and f["responded_at"] and f["responded_at"] > (_dt_now() - timedelta(days=RESEND_AFTER_DECLINE_DAYS)).strftime("%Y-%m-%dT%H:%M:%S.%fZ"):
                need(False, 409, "conflict", f"So'rov rad etilgan. {RESEND_AFTER_DECLINE_DAYS} kundan keyin qayta yuborishingiz mumkin.")
        need(conn.execute("SELECT COUNT(*) FROM friendships WHERE requester_id=? AND status='pending'", (me,)).fetchone()[0] < MAX_PENDING_OUT,
             429, "too_many", "Javob kutilayotgan so'rovlar juda ko'p.")
        if f:
            conn.execute("UPDATE friendships SET status='pending',requester_id=?,created_at=?,responded_at=NULL WHERE id=?", (me, now, f["id"]))
        else:
            conn.execute("INSERT INTO friendships(pair_a,pair_b,requester_id,status,created_at) VALUES (?,?,?,'pending',?)", (pa, pb, me, now))
        notify.push(conn, [other], "Do'stlik so'rovi", f"{_name(sender)} sizga do'stlik so'rovi yubordi. «Do'stlar» bo'limida qabul qiling yoki rad eting.")
    return {"relation": relation(conn, me, other)}


def _dt_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def _accept(conn, f, me: int) -> dict:
    """Tranzaksiya ichida."""
    conn.execute("UPDATE friendships SET status='accepted',responded_at=? WHERE id=?", (utcnow(), f["id"]))
    other = f["pair_b"] if f["pair_a"] == me else f["pair_a"]
    mer = conn.execute("SELECT first_name,last_name FROM students WHERE user_id=?", (me,)).fetchone()
    if f["requester_id"] != me:
        notify.push(conn, [other], "Do'stlik qabul qilindi", f"{_name(mer)} do'stlik so'rovingizni qabul qildi.")
    for u in (me, other):
        achievements.on_event(conn, u, top10=False)
    return {"relation": {"status": "friends", "id": f["id"]}}


def respond(conn, me: int, request_id: int, accept: bool) -> dict:
    with tx(conn):
        f = conn.execute("SELECT * FROM friendships WHERE id=? AND (pair_a=? OR pair_b=?)", (request_id, me, me)).fetchone()
        need(f and f["status"] == "pending" and f["requester_id"] != me, 404, "not_found", "So'rov topilmadi.")
        other = f["pair_b"] if f["pair_a"] == me else f["pair_a"]
        ok = conn.execute("SELECT 1 FROM users WHERE id=? AND status='active'", (other,)).fetchone()
        if accept and ok:
            return _accept(conn, f, me)
        conn.execute("UPDATE friendships SET status='declined',responded_at=? WHERE id=?", (utcnow(), f["id"]))
    return {"relation": {"status": "none"}}


def cancel_or_remove(conn, me: int, other: int) -> dict:
    """O'z so'rovini bekor qilish yoki do'stlikni tugatish (olingan medallar saqlanadi)."""
    with tx(conn):
        f = _friendship(conn, me, other)
        need(f and (f["status"] == "accepted" or (f["status"] == "pending" and f["requester_id"] == me)), 404, "not_found", "Bunday do'stlik yoki so'rov yo'q.")
        conn.execute("DELETE FROM friendships WHERE id=?", (f["id"],))
    return {"relation": {"status": "none"}}


def lists(conn, me: int) -> dict:
    friends, incoming, outgoing = [], [], []
    for r in conn.execute(
            "SELECT f.id AS fid,f.status,f.requester_id,f.created_at,s.user_id,s.first_name,s.last_name,u.avatar_media_id AS av FROM friendships f "
            "JOIN students s ON s.user_id=(CASE WHEN f.pair_a=? THEN f.pair_b ELSE f.pair_a END) JOIN users u ON u.id=s.user_id "
            "WHERE (f.pair_a=? OR f.pair_b=?) AND f.status IN ('accepted','pending') AND u.status='active' ORDER BY f.created_at DESC", (me, me, me)):
        c = _card(conn, r)
        c["request_id"] = r["fid"]
        c["since"] = r["created_at"]
        if r["status"] == "accepted":
            friends.append(c)
        elif r["requester_id"] == me:
            outgoing.append(c)
        else:
            incoming.append(c)
    rt = points.ratings(conn, [x["id"] for x in friends])
    for x in friends:
        x["points"] = rt.get(x["id"], {}).get("score", 0)
    friends.sort(key=lambda x: (-x["points"], x["last_name"]))
    return {"friends": friends, "incoming": incoming, "outgoing": outgoing}


def counts(conn, me: int) -> dict:
    n = conn.execute("SELECT COUNT(*) FROM friendships f JOIN users u ON u.id=f.requester_id WHERE (f.pair_a=? OR f.pair_b=?) AND f.status='pending' "
                     "AND f.requester_id!=? AND u.status='active'", (me, me, me)).fetchone()[0]
    return {"incoming": n}
