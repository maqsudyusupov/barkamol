"""Ball (XP) va reyting. Ball ishlash QIYIN va faqat haqiqiy natija uchun beriladi.

  * Ball faqat TUGATILGAN va kamida 50% to'g'ri yechilgan urinish uchun beriladi. Testni boshlash, tashlab ketish yoki
    50% dan past natija — ball yo'q.
  * Shunday urinishdagi har bir to'g'ri javob +1 ball (har qanday test turi, xatolar ustida ishlash ham); bir savol uchun bir kunda 1 marta.
  * Bir kunda 100 ballga yetsa +10, 200 balldan oshsa +30 bonus (har biri kuniga 1 marta).
  * Umrbod 600 ballga (600 ta to'g'ri javob) yetsa +50 bonus (1 marta).

Ikki xil ro'yxat:
  * Hali ball ishlamagan o'quvchi ro'yxatda ko'rsatilmaydi (haftalikda — shu hafta ball olmagan; «Hammasi»da — umuman ball ishlamagan).
  * «Shu hafta» — faqat shu haftada (dushanbadan) ishlangan ball; har hafta 0 dan boshlanadi va umumiy ballga TA'SIR QILMAYDI.
  * «Hammasi» — umumiy reyting ball: faollik to'xtasa ball kamayadi. Ketma-ket 2 kun faolsiz bo'lish kechiriladi, 3-kundan boshlab har kuni
    joriy ballning 3 foizi (kamida 3 ball) ayriladi; ball 0 dan pastga tushmaydi. Faol kun — kamida bitta savolga javob berilgan kun.
"""
from datetime import date, timedelta

from . import common
from .common import need, today

CORRECT, MIN_PERCENT = 1, 50
BONUS_100, BONUS_200, BONUS_600 = 10, 30, 50
GRACE_DAYS, DECAY_PCT, DECAY_MIN = 2, 0.03, 3
LIMIT = 50


def _add(conn, student_id: int, kind: str, points: int, ref_id: int = 0) -> bool:
    cur = conn.execute("INSERT OR IGNORE INTO xp_events(student_id,kind,points,ref_id,day,created_at) VALUES (?,?,?,?,?,datetime('now'))",
                       (student_id, kind, points, ref_id, today()))
    return cur.rowcount > 0


def on_answer(conn, student_id: int, question_id: int, ok: bool, mastered: bool = False) -> None:
    """Javob berilganda faqat faol kun belgilanadi. Ball BERILMAYDI — u urinish yakunida (on_attempt_done) hisoblanadi."""
    _add(conn, student_id, "active", 0)


def _day_points(conn, sid: int) -> int:
    return conn.execute("SELECT COALESCE(SUM(points),0) FROM xp_events WHERE student_id=? AND kind='correct' AND day=?", (sid, today())).fetchone()[0]


def on_attempt_done(conn, a, score: int, passed) -> None:
    """Urinish yakunlanganda (exam._finalize): kamida 50% to'g'ri bo'lsa har bir to'g'ri javobga +1, so'ng bonuslar."""
    sid, aid, total = a["student_id"], a["id"], a["total"]
    _add(conn, sid, "active", 0)
    if not total or score * 100 < MIN_PERCENT * total:
        return
    for r in conn.execute("SELECT question_id FROM attempt_answers WHERE attempt_id=? AND is_correct=1", (aid,)).fetchall():
        if not conn.execute("SELECT 1 FROM xp_events WHERE student_id=? AND kind='correct' AND ref_id=? AND day=?", (sid, r[0], today())).fetchone():
            _add(conn, sid, "correct", CORRECT, r[0])
    day = _day_points(conn, sid)
    if day >= 100:
        _add(conn, sid, "bonus100", BONUS_100)
    if day > 200:
        _add(conn, sid, "bonus200", BONUS_200)
    life = conn.execute("SELECT COALESCE(SUM(points),0) FROM xp_events WHERE student_id=? AND kind='correct'", (sid,)).fetchone()[0]
    if life >= 600 and not conn.execute("SELECT 1 FROM xp_events WHERE student_id=? AND kind='bonus600'", (sid,)).fetchone():
        _add(conn, sid, "bonus600", BONUS_600)


def _week_start() -> str:
    d = date.fromisoformat(today())
    return (d - timedelta(days=d.weekday())).isoformat()


def _short(first: str, last: str, full: bool) -> str:
    return f"{first} {last}" if full else f"{first} {(last or '')[:1]}.".strip()


def _decay(score: int, idle_from: int, days: int) -> int:
    """Ketma-ket faolsiz `days` kun (idle_from — birinchisining tartib raqami, 1 dan) o'tgandan keyingi ball."""
    for i in range(idle_from, idle_from + days):
        if i > GRACE_DAYS:
            if score <= 0:
                return 0
            score = max(0, score - max(DECAY_MIN, round(score * DECAY_PCT)))
    return score


def ratings(conn, ids: list[int]) -> dict[int, dict]:
    """Umumiy reyting ball: ishlangan ball minus faolsizlik jarimasi. {id: {score, earned, idle_days}}."""
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    by: dict[int, list] = {}
    for r in conn.execute(f"SELECT student_id,day,SUM(points) AS p FROM xp_events WHERE student_id IN ({marks}) GROUP BY student_id,day ORDER BY student_id,day", ids):
        by.setdefault(r["student_id"], []).append((r["day"], r["p"]))
    now = date.fromisoformat(today())
    out = {}
    for sid, days in by.items():
        score = earned = 0
        prev = None
        for day_s, p in days:
            d = date.fromisoformat(day_s)
            if prev is not None:
                score = _decay(score, 1, (d - prev).days - 1)
            score += p; earned += p; prev = d
        score = _decay(score, 1, max(0, (now - prev).days - 1))        # bugun hali tugamagan — jarima yozilmaydi
        out[sid] = {"score": score, "earned": earned, "idle_days": (now - prev).days}
    return out


def _avatar(av) -> str | None:
    return f"/api/v1/media/{av}" if av else None


def board(conn, ids: list[int], period: str, me: int | None, full_names: bool, limit: int = LIMIT) -> dict:
    need(period in ("week", "all"), 422, "validation", "Davr 'week' yoki 'all' bo'lishi kerak.")
    if not ids:
        return {"items": [], "me": None, "total": 0, "period": period}
    marks = ",".join("?" * len(ids))
    people = conn.execute(
        f"SELECT s.user_id AS id,s.first_name,s.last_name,u.avatar_media_id AS av,"
        f" (SELECT g.name FROM group_members m JOIN groups g ON g.id=m.group_id WHERE m.student_id=s.user_id AND m.left_at IS NULL ORDER BY m.id DESC LIMIT 1) AS group_name "
        f"FROM students s JOIN users u ON u.id=s.user_id WHERE s.user_id IN ({marks})", ids).fetchall()
    if period == "week":
        pts = {r[0]: r[1] for r in conn.execute(f"SELECT student_id,SUM(points) FROM xp_events WHERE day>=? AND student_id IN ({marks}) GROUP BY student_id", [_week_start(), *ids])}
        rt = {}
    else:
        rt = ratings(conn, ids)
        pts = {k: v["score"] for k, v in rt.items()}
    # reytingda faqat ball ishlay boshlaganlar ko'rinadi: haftalikda shu hafta ball olganlar, «Hammasi»da umumiy ball ishlaganlar
    people = [r for r in people if (pts.get(r["id"], 0) > 0 if period == "week" else rt.get(r["id"], {}).get("earned", 0) > 0)]
    rows = sorted(people, key=lambda r: (-pts.get(r["id"], 0), -rt.get(r["id"], {}).get("earned", 0), r["last_name"], r["first_name"], r["id"]))
    out, rank, prev = [], 0, None
    for i, r in enumerate(rows, 1):
        p = pts.get(r["id"], 0)
        if p != prev:
            rank, prev = i, p
        idle = rt.get(r["id"], {}).get("idle_days")
        out.append({"rank": rank, "id": r["id"] if full_names else None, "name": _short(r["first_name"], r["last_name"], full_names),
                    "group": r["group_name"], "points": p, "me": r["id"] == me, "avatar": _avatar(r["av"]),
                    "idle_days": idle if (idle is not None and idle > GRACE_DAYS) else 0})
    mine = next((x for x in out if x["me"]), None)
    return {"items": out[:limit], "me": mine, "total": len(out), "period": period}


def student_ids(conn, scope: str, group_id: int | None = None, branch_id: int | None = None) -> list[int]:
    if scope == "group":
        return [r[0] for r in conn.execute("SELECT m.student_id FROM group_members m JOIN users u ON u.id=m.student_id "
                                           "WHERE m.group_id=? AND m.left_at IS NULL AND u.status='active'", (group_id,))]
    if scope == "branch":
        return [r[0] for r in conn.execute("SELECT DISTINCT e.student_id FROM enrollments e JOIN users u ON u.id=e.student_id "
                                           "WHERE e.branch_id=? AND e.status='active' AND u.status='active'", (branch_id,))]
    return [r[0] for r in conn.execute("SELECT s.user_id FROM students s JOIN users u ON u.id=s.user_id WHERE u.status='active'")]


def leaderboard_for_student(conn, student_id: int, scope: str, period: str) -> dict:
    need(scope in ("group", "branch", "all"), 422, "validation", "Doira 'group', 'branch' yoki 'all' bo'lishi kerak.")
    e = conn.execute("SELECT e.branch_id,e.group_id,b.name AS branch_name,g.name AS group_name FROM enrollments e JOIN branches b ON b.id=e.branch_id "
                     "LEFT JOIN groups g ON g.id=e.group_id WHERE e.student_id=? AND e.status='active' ORDER BY e.id DESC LIMIT 1", (student_id,)).fetchone()
    title = "Umumiy reyting"
    if scope == "group":
        need(e and e["group_id"], 409, "no_group", "Siz hali guruhga biriktirilmagansiz.")
        ids, title = student_ids(conn, "group", group_id=e["group_id"]), f"Guruh: {e['group_name']}"
    elif scope == "branch":
        need(e, 409, "no_group", "Siz hali kursga yozilmagansiz.")
        ids, title = student_ids(conn, "branch", branch_id=e["branch_id"]), f"Filial: {e['branch_name']}"
    else:
        ids = student_ids(conn, "all")
    d = board(conn, ids, period, student_id, False)
    st = standing(conn, student_id)
    d.update({"scope": scope, "title": title, "my_points": points_of(conn, student_id, period), "my_idle_days": st["idle_days"] or 0,
              "my_lost": st["lost"], "grace_days": GRACE_DAYS})
    return d


def points_of(conn, student_id: int, period: str = "all") -> int:
    if period == "week":
        return conn.execute("SELECT COALESCE(SUM(points),0) FROM xp_events WHERE student_id=? AND day>=?", (student_id, _week_start())).fetchone()[0]
    return ratings(conn, [student_id]).get(student_id, {"score": 0})["score"]


def standing(conn, student_id: int) -> dict:
    """O'quvchining umumiy holati: ball, ishlangan jami va faolsizlik sababli yo'qotilgan ball."""
    r = ratings(conn, [student_id]).get(student_id)
    if not r:
        return {"score": 0, "earned": 0, "lost": 0, "idle_days": None}
    return {"score": r["score"], "earned": r["earned"], "lost": r["earned"] - r["score"], "idle_days": r["idle_days"]}


def leaderboard_for_staff(conn, scope: str, period: str, group_id=None, branch_id=None) -> dict:
    need(scope in ("group", "branch", "all"), 422, "validation", "Doira noto'g'ri.")
    if scope == "group":
        need(group_id, 422, "validation", "Guruhni tanlang.")
    if scope == "branch":
        need(branch_id, 422, "validation", "Filialni tanlang.")
    d = board(conn, student_ids(conn, scope, group_id, branch_id), period, None, True)
    d["scope"] = scope
    return d
