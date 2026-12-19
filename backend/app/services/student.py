"""O'quvchi ko'rinishi: faqat o'z ma'lumotlari (ownership har bir so'rovda student_id bo'yicha)."""
from ..db import tx, utcnow
from ..errors import ServiceError
from . import exam, finance, learning, media as media_svc, notify, points, richtext
from . import blocks as blocks_svc
from .common import need, page


def _groups(conn, student_id: int) -> list[int]:
    return [r[0] for r in conn.execute("SELECT group_id FROM group_members WHERE student_id=? AND left_at IS NULL", (student_id,))]


def profile(conn, student_id: int) -> dict:
    s = conn.execute("SELECT * FROM students WHERE user_id=?", (student_id,)).fetchone()
    need(s, 404, "not_found", "O'quvchi topilmadi.")
    e = conn.execute(
        "SELECT e.id,e.start_date,e.status,c.name AS course_name,c.duration_days,b.name AS branch_name,g.id AS group_id,g.name AS group_name "
        "FROM enrollments e JOIN courses c ON c.id=e.course_id JOIN branches b ON b.id=e.branch_id LEFT JOIN groups g ON g.id=e.group_id "
        "WHERE e.student_id=? AND e.status='active' ORDER BY e.id DESC LIMIT 1", (student_id,)).fetchone()
    teachers = []
    if e and e["group_id"]:
        teachers = [f"{r['first_name']} {r['last_name']}" for r in conn.execute(
            "SELECT t.first_name,t.last_name FROM teacher_groups tg JOIN teachers t ON t.user_id=tg.teacher_id "
            "WHERE tg.group_id=? AND tg.ended_at IS NULL", (e["group_id"],))]
    return {"first_name": s["first_name"], "last_name": s["last_name"], "birth_date": s["birth_date"],
            "course_start_date": s["course_start_date"], "phone": s["phone"],
            "enrollment": dict(e) if e else None, "teachers": teachers}


def lessons(conn, student_id: int) -> list[dict]:
    gids = _groups(conn, student_id)
    if not gids:
        return []
    rows = conn.execute(
        f"SELECT DISTINCT l.id,l.category,l.title,l.description,l.updated_at,"
        f" (SELECT 1 FROM lesson_progress p WHERE p.lesson_id=l.id AND p.student_id=?) AS done "
        f"FROM lessons l JOIN lesson_assignments la ON la.lesson_id=l.id "
        f"WHERE l.status='published' AND la.group_id IN ({','.join('?' * len(gids))}) ORDER BY l.id DESC",
        (student_id, *gids))
    return [{**dict(r), "done": bool(r["done"])} for r in rows]


def get_lesson(conn, student_id: int, lesson_id: int) -> dict:
    gids = _groups(conn, student_id)
    r = None
    if gids:
        r = conn.execute(
            f"SELECT l.* FROM lessons l JOIN lesson_assignments la ON la.lesson_id=l.id WHERE l.id=? AND l.status='published' "
            f"AND la.group_id IN ({','.join('?' * len(gids))}) LIMIT 1", (lesson_id, *gids)).fetchone()
    need(r, 404, "not_found", "Dars topilmadi.")   # biriktirilmagan darsni ko'rib bo'lmaydi
    d = blocks_svc.present_row(conn, {k: r[k] for k in ("id", "title", "category", "description", "body", "blocks")}, "lesson", lesson_id)
    d["has_mini_test"] = bool(r["mini_test_id"])
    d["done"] = bool(conn.execute("SELECT 1 FROM lesson_progress WHERE student_id=? AND lesson_id=?", (student_id, lesson_id)).fetchone())
    return d


def complete_lesson(conn, student_id: int, lesson_id: int) -> dict:
    get_lesson(conn, student_id, lesson_id)
    with tx(conn):
        conn.execute("INSERT OR IGNORE INTO lesson_progress(student_id,lesson_id,completed_at) VALUES (?,?,?)", (student_id, lesson_id, utcnow()))
    return {"done": True}


def tests(conn, student_id: int) -> dict:
    """Ochiq (amaliy) testlar va o'quvchiga berilgan topshiriqlar."""
    gids = _groups(conn, student_id)
    now = utcnow()
    public = [dict(r) for r in conn.execute(
        "SELECT t.id,t.title,t.description,t.time_limit_seconds,(SELECT COUNT(*) FROM test_questions q WHERE q.test_id=t.id) AS question_count "
        "FROM test_collections t WHERE t.status='published' AND t.is_public=1 ORDER BY t.id DESC")]
    sql = ("SELECT a.id,a.test_id,t.title,a.start_at,a.deadline_at,a.attempts_limit,a.pass_percent,"
           " (SELECT COUNT(*) FROM test_attempts ta WHERE ta.assignment_id=a.id AND ta.student_id=?) AS used,"
           " (SELECT COUNT(*) FROM test_questions q WHERE q.test_id=t.id) AS question_count "
           "FROM test_assignments a JOIN test_collections t ON t.id=a.test_id WHERE t.status='published' AND "
           "((a.target_type='student' AND a.target_id=?)")
    args: list = [student_id, student_id]
    if gids:
        sql += f" OR (a.target_type='group' AND a.target_id IN ({','.join('?' * len(gids))}))"; args += gids
    sql += ") ORDER BY a.deadline_at"
    assigned = []
    for r in conn.execute(sql, args):
        d = dict(r)
        d["state"] = ("upcoming" if d["start_at"] > now else "closed" if d["deadline_at"] <= now
                      else "exhausted" if d["used"] >= d["attempts_limit"] else "open")
        assigned.append(d)
    return {"public": public, "assigned": assigned}


def attendance(conn, student_id: int) -> dict:
    rows = [dict(r) for r in conn.execute(
        "SELECT lesson_date,status,note FROM attendance WHERE student_id=? ORDER BY lesson_date DESC LIMIT 100", (student_id,))]
    total = len(rows)
    present = sum(1 for r in rows if r["status"] in ("present", "late"))
    return {"items": rows, "total": total, "present": present, "percent": round(100 * present / total) if total else None}


LEVELS = [(0, "Yangi boshlovchi"), (100, "Havaskor"), (200, "Ishtiyoqmand"), (300, "Tajribali"), (450, "Mohir"),
          (600, "Usta"), (800, "Ekspert"), (1000, "Chempion"), (1500, "Yo'l qiroli"), (2500, "Afsona")]
DAILY_GOAL = 20


def gamify(conn, student_id: int, points_all: int) -> dict:
    """O'yin elementlari: daraja, ketma-ket kunlar (streak), kunlik maqsad."""
    from datetime import date, timedelta
    from .common import today
    days = {r[0] for r in conn.execute("SELECT DISTINCT day FROM xp_events WHERE student_id=? AND kind='active' ORDER BY day DESC LIMIT 400", (student_id,))}
    d = date.fromisoformat(today())
    if d.isoformat() not in days:          # bugun hali o'qimagan bo'lsa, kechagi ketma-ketlik saqlanib turadi
        d -= timedelta(days=1)
    streak = 0
    while d.isoformat() in days:
        streak += 1
        d -= timedelta(days=1)
    idx = max(i for i, (th, _) in enumerate(LEVELS) if points_all >= th)
    nxt = LEVELS[idx + 1][0] if idx + 1 < len(LEVELS) else None
    answered = conn.execute("SELECT COUNT(*) FROM attempt_answers aa JOIN test_attempts a ON a.id=aa.attempt_id WHERE a.student_id=? AND substr(aa.answered_at,1,10)=?",
                            (student_id, today())).fetchone()[0]
    return {"level": idx + 1, "level_name": LEVELS[idx][1], "level_from": LEVELS[idx][0], "next_at": nxt, "streak": streak,
            "answered_today": answered, "daily_goal": DAILY_GOAL}


def dashboard(conn, student_id: int) -> dict:
    exam.expire_overdue(conn, student_id)
    p = profile(conn, student_id)
    tst = tests(conn, student_id)
    ls = lessons(conn, student_id)
    fin = finance.student_finance(conn, student_id)
    debt = sum(max(0, c["balance_uzs"]) for c in fin)
    out = {"profile": p, "stats": exam.stats(conn, student_id), "current_attempt": exam.current_attempt(conn, student_id),
            "open_assignments": [a for a in tst["assigned"] if a["state"] == "open"],
            "lessons_total": len(ls), "lessons_done": sum(1 for l in ls if l["done"]),
            "attendance": attendance(conn, student_id)["percent"], "debt_uzs": debt,
            "unread_notifications": notify.unread(conn, student_id), "learning": learning.dashboard_extras(conn, student_id),
            "points": {"week": points.points_of(conn, student_id, "week"), "all": points.points_of(conn, student_id, "all")}}
    out["game"] = gamify(conn, student_id, out["points"]["all"])
    return out
