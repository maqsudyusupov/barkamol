"""O'quv tajribasi (References v2: REF-01..REF-11): biletlar, xatolar ro'yxati, kunlik faollik/maqsad/streak,
mavzu kesimidagi tahlil, yo'l belgilari kutubxonasi, bosh sahifa bloklari.

Eslatma: "mavzu" sifatida mavjud savol toifalari (question_categories) ishlatiladi.
"""
import json
from datetime import date, timedelta

from ..db import tx, utcnow
from . import audit, media as media_svc, notify, points
from . import settings as sysset
from .common import need, page, today

REVIEW_GAPS = (1, 3, 7, 14, 30)   # o'zlashtirilgan xatoni takrorlash oraliqlari (kun)
MASTERED_AFTER = 3   # ketma-ket to'g'ri javoblar -> "o'zlashtirildi" (hujjat 20.3: 2–3 marta)


# ----------------------------------------------------------------- natijani qayd etish (exam.py chaqiradi)

def record_result(conn, student_id: int, question_id: int, ok: bool) -> None:
    """Tranzaksiya ichida. Xato -> xatolar ro'yxatiga; to'g'ri javob darhol o'chirmaydi, ketma-ket to'g'rilar sanaladi."""
    now, day = utcnow(), today()
    conn.execute("INSERT INTO student_activity_daily(student_id,activity_date,answered_count,correct_count) VALUES (?,?,1,?) "
                 "ON CONFLICT(student_id,activity_date) DO UPDATE SET answered_count=answered_count+1, correct_count=correct_count+?",
                 (student_id, day, int(ok), int(ok)))
    conn.execute("INSERT INTO question_attempt_stats(student_id,question_id,attempts,correct_count,last_answered_at) VALUES (?,?,1,?,?) "
                 "ON CONFLICT(student_id,question_id) DO UPDATE SET attempts=attempts+1, correct_count=correct_count+?, last_answered_at=?",
                 (student_id, question_id, int(ok), now, int(ok), now))
    m = conn.execute("SELECT * FROM student_mistakes WHERE student_id=? AND question_id=?", (student_id, question_id)).fetchone()
    mastered = False
    if not ok:
        if m:
            conn.execute("UPDATE student_mistakes SET wrong_count=wrong_count+1,last_wrong_at=?,consecutive_correct=0,status='active',"
                         "review_stage=0,next_review_at=NULL WHERE student_id=? AND question_id=?", (now, student_id, question_id))
        else:
            conn.execute("INSERT INTO student_mistakes(student_id,question_id,first_wrong_at,last_wrong_at) VALUES (?,?,?,?)",
                         (student_id, question_id, now, now))
    elif m and m["status"] == "active":
        c = m["consecutive_correct"] + 1
        conn.execute("UPDATE student_mistakes SET consecutive_correct=?, status=? WHERE student_id=? AND question_id=?",
                     (c, "mastered" if c >= MASTERED_AFTER else "active", student_id, question_id))
        mastered = c >= MASTERED_AFTER
        if mastered:   # o'zlashtirildi -> 1 kundan keyin takrorlash
            conn.execute("UPDATE student_mistakes SET review_stage=0,next_review_at=? WHERE student_id=? AND question_id=?",
                         ((date.fromisoformat(day) + timedelta(days=REVIEW_GAPS[0])).isoformat(), student_id, question_id))
    elif m and m["status"] == "mastered" and m["next_review_at"] and m["next_review_at"] <= day:   # muddatli takrorlash to'g'ri yechildi
        st = min(m["review_stage"] + 1, len(REVIEW_GAPS) - 1)
        conn.execute("UPDATE student_mistakes SET review_stage=?,next_review_at=? WHERE student_id=? AND question_id=?",
                     (st, (date.fromisoformat(day) + timedelta(days=REVIEW_GAPS[st])).isoformat(), student_id, question_id))
    points.on_answer(conn, student_id, question_id, bool(ok), mastered)


def due_review_ids(conn, student_id: int) -> list[int]:
    """Takrorlash muddati kelgan (o'zlashtirilgan) savollar — oraliq takrorlash (1/3/7/14/30 kun)."""
    return [r[0] for r in conn.execute(
        "SELECT m.question_id FROM student_mistakes m JOIN questions q ON q.id=m.question_id "
        "WHERE m.student_id=? AND m.status='mastered' AND m.next_review_at IS NOT NULL AND m.next_review_at<=? AND q.status='published'",
        (student_id, today()))]


def active_mistake_ids(conn, student_id: int) -> list[int]:
    """Faqat hozir nashr qilingan savollar (eski versiya emas, eng so'nggi Published)."""
    return [r[0] for r in conn.execute(
        "SELECT m.question_id FROM student_mistakes m JOIN questions q ON q.id=m.question_id "
        "WHERE m.student_id=? AND m.status='active' AND q.status='published'", (student_id,))]


# ----------------------------------------------------------------- xatolar daftari, maqsad, streak

def mistakes(conn, student_id: int, status: str = "active", limit=50, offset=0) -> dict:
    limit, offset = page(limit, offset)
    need(status in ("active", "mastered"), 422, "validation", "Noto'g'ri holat.")
    rows = []
    for r in conn.execute(
            "SELECT m.question_id,m.wrong_count,m.last_wrong_at,m.consecutive_correct,m.status,q.content,q.difficulty,q.status AS qstatus,"
            " COALESCE(c.name,'Toifasiz') AS topic FROM student_mistakes m JOIN questions q ON q.id=m.question_id "
            "LEFT JOIN question_categories c ON c.id=q.category_id WHERE m.student_id=? AND m.status=? "
            "ORDER BY m.last_wrong_at DESC LIMIT ? OFFSET ?", (student_id, status, limit, offset)):
        c = json.loads(r["content"])
        rows.append({"question_id": r["question_id"], "text": c["text"], "media": c.get("media"), "topic": r["topic"],
                     "difficulty": r["difficulty"], "wrong_count": r["wrong_count"], "last_wrong_at": r["last_wrong_at"],
                     "consecutive_correct": r["consecutive_correct"], "needed": MASTERED_AFTER, "i18n": ({k: {"text": v["text"]} for k, v in (c.get("i18n") or {}).items()} or None),
                     "available": r["qstatus"] == "published"})
    cnt = {s: conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status=?", (student_id, s)).fetchone()[0]
           for s in ("active", "mastered")}
    return {"items": rows, "active": cnt["active"], "mastered": cnt["mastered"]}


def explain_mistake(conn, student_id: int, qid: int) -> dict:
    """O-03: xato qilingan savol — to'g'ri javob, umumiy izoh, har bir variant nega noto'g'ri va tegishli dars. Faqat o'quvchining o'z xatolari."""
    m = conn.execute("SELECT 1 FROM student_mistakes WHERE student_id=? AND question_id=?", (student_id, qid)).fetchone()
    need(m, 404, "not_found", "Bu savol xatolaringiz orasida yo'q.")
    r = conn.execute("SELECT q.content,q.status,COALESCE(c.name,'') AS topic FROM questions q LEFT JOIN question_categories c ON c.id=q.category_id WHERE q.id=?", (qid,)).fetchone()
    need(r and r["status"] == "published", 404, "not_found", "Savol hozir mavjud emas.")
    c = json.loads(r["content"])
    lessons = [dict(x) for x in conn.execute("SELECT id,title FROM lessons WHERE status='published' AND deleted_at IS NULL AND category=? ORDER BY id LIMIT 3", (r["topic"],))] if r["topic"] else []
    return {"question_id": qid, "text": c["text"], "media": c.get("media"), "options": c["options"], "correct": c["correct"],
            "explanation": c.get("explanation", ""), "option_notes": c.get("option_notes") or {}, "reference": c.get("reference"),
            "topic": r["topic"], "lessons": lessons, "i18n": (c.get("i18n") or None)}


def get_goals(conn, student_id: int) -> dict:
    r = conn.execute("SELECT daily_target,weekly_target,reminder_enabled,exam_date FROM student_learning_goals WHERE student_id=?", (student_id,)).fetchone()
    return dict(r) if r else {"daily_target": 10, "weekly_target": 70, "reminder_enabled": 0, "exam_date": None}


def set_goals(conn, student_id: int, daily_target: int, weekly_target: int, reminder_enabled: bool = False, exam_date: str | None = None) -> dict:
    if exam_date:
        try:
            ed = date.fromisoformat(exam_date)
        except ValueError:
            ed = None
        need(ed and ed >= date.fromisoformat(today()), 422, "validation", "Imtihon sanasi bugundan oldin bo'lmasligi kerak (YYYY-OO-KK).")
    else:
        exam_date = None
    need(isinstance(daily_target, int) and 5 <= daily_target <= 200, 422, "validation", "Kunlik maqsad 5 dan 200 gacha bo'lishi kerak.")
    need(isinstance(weekly_target, int) and daily_target <= weekly_target <= 1400, 422, "validation",
         "Haftalik maqsad kunlik maqsaddan kam bo'lmasligi kerak (eng ko'pi 1400).")
    with tx(conn):
        conn.execute("INSERT INTO student_learning_goals(student_id,daily_target,weekly_target,reminder_enabled,exam_date) VALUES (?,?,?,?,?) "
                     "ON CONFLICT(student_id) DO UPDATE SET daily_target=excluded.daily_target, weekly_target=excluded.weekly_target,"
                     " reminder_enabled=excluded.reminder_enabled, exam_date=excluded.exam_date",
                     (student_id, daily_target, weekly_target, int(bool(reminder_enabled)), exam_date))
    return get_goals(conn, student_id)


def _activity(conn, student_id: int, since: str) -> dict:
    return {r["activity_date"]: (r["answered_count"], r["correct_count"]) for r in conn.execute(
        "SELECT activity_date,answered_count,correct_count FROM student_activity_daily WHERE student_id=? AND activity_date>=?", (student_id, since))}


def streak(conn, student_id: int) -> dict:
    days = sorted((r[0] for r in conn.execute(
        "SELECT activity_date FROM student_activity_daily WHERE student_id=? AND answered_count>0", (student_id,))), reverse=True)
    if not days:
        return {"current": 0, "best": 0, "last_activity_date": None}
    ds = [date.fromisoformat(d) for d in days]
    best = run = 1
    for a, b in zip(ds, ds[1:]):
        run = run + 1 if (a - b).days == 1 else 1
        best = max(best, run)
    t = date.fromisoformat(today())
    cur = 0
    if (t - ds[0]).days <= 1:   # bugun yoki kecha o'qigan bo'lsa seriya davom etadi
        cur = 1
        for a, b in zip(ds, ds[1:]):
            if (a - b).days == 1:
                cur += 1
            else:
                break
    return {"current": cur, "best": best, "last_activity_date": days[0]}


def weekly(conn, student_id: int) -> dict:
    t = date.fromisoformat(today())
    first = (t - timedelta(days=6)).isoformat()
    act = _activity(conn, student_id, first)
    out = []
    for i in range(7):
        d = (t - timedelta(days=6 - i)).isoformat()
        a, c = act.get(d, (0, 0))
        out.append({"date": d, "answered": a, "correct": c})
    return {"days": out, "answered": sum(x["answered"] for x in out), "correct": sum(x["correct"] for x in out)}


def topic_stats(conn, student_id: int) -> dict:
    """REF-08: mavzu kesimida tahlil — kuchli/zaif mavzular, eng ko'p xato qilingan savollar, vaqt sarfi."""
    topics = []
    for r in conn.execute(
            "SELECT q.category_id AS category_id, COALESCE(c.name,'Toifasiz') AS topic, COUNT(*) AS answered, SUM(aa.is_correct) AS correct, "
            " AVG(aa.response_time_ms) AS avg_ms FROM attempt_answers aa JOIN test_attempts ta ON ta.id=aa.attempt_id "
            "JOIN questions q ON q.id=aa.question_id LEFT JOIN question_categories c ON c.id=q.category_id "
            "WHERE ta.student_id=? GROUP BY q.category_id ORDER BY topic", (student_id,)):
        acc = round(100 * r["correct"] / r["answered"])
        label = "insufficient" if r["answered"] < 3 else "strong" if acc >= 80 else "weak" if acc < 60 else "medium"
        topics.append({"category_id": r["category_id"], "topic": r["topic"], "answered": r["answered"], "accuracy": acc,
                       "avg_seconds": round(r["avg_ms"] / 1000, 1) if r["avg_ms"] else None, "level": label})
    top = []
    for r in conn.execute(
            "SELECT m.question_id,m.wrong_count,q.content,COALESCE(c.name,'Toifasiz') AS topic FROM student_mistakes m "
            "JOIN questions q ON q.id=m.question_id LEFT JOIN question_categories c ON c.id=q.category_id "
            "WHERE m.student_id=? ORDER BY m.wrong_count DESC, m.last_wrong_at DESC LIMIT 10", (student_id,)):
        top.append({"question_id": r["question_id"], "text": json.loads(r["content"])["text"], "topic": r["topic"], "wrong_count": r["wrong_count"]})
    return {"topics": topics, "strong": [t for t in topics if t["level"] == "strong"],
            "weak": sorted((t for t in topics if t["level"] == "weak"), key=lambda t: t["accuracy"]), "top_mistakes": top}


def study_plan(conn, student_id: int) -> dict | None:
    """Imtihon sanasigacha reja: qolgan kunlar va kuniga tavsiya etilgan savollar soni (faqat maslahat, maqsadni o'zgartirmaydi)."""
    g = get_goals(conn, student_id)
    if not g.get("exam_date"):
        return None
    days = (date.fromisoformat(g["exam_date"]) - date.fromisoformat(today())).days
    total = conn.execute("SELECT COUNT(*) FROM questions WHERE status='published' AND needs_image=0").fetchone()[0]
    seen = conn.execute("SELECT COUNT(*) FROM question_attempt_stats s JOIN questions q ON q.id=s.question_id "
                        "WHERE s.student_id=? AND s.correct_count>0 AND q.status='published'", (student_id,)).fetchone()[0]
    left = max(0, total - seen)
    mk = conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='active'", (student_id,)).fetchone()[0]
    work = left + mk * 2 + len(due_review_ids(conn, student_id))
    rec = None if days <= 0 else max(5, min(200, -(-work // days)))
    if days < 0:
        msg = "Imtihon sanasi o'tib ketgan — yangi sana belgilang."
    elif days == 0:
        msg = "Imtihon bugun! Omad tilaymiz 🍀"
    elif left == 0 and mk == 0:
        msg = "Barcha savollar ko'rib chiqilgan — takrorlash bilan davom eting."
    else:
        msg = f"Imtihongacha {days} kun. Hali yechilmagan: {left} ta savol, faol xato: {mk} ta."
    return {"exam_date": g["exam_date"], "days_left": days, "unseen": left, "mistakes_active": mk, "recommended_daily": rec,
            "on_track": rec is None or rec <= g["daily_target"], "message": msg}


def dashboard_extras(conn, student_id: int) -> dict:
    """Bosh sahifaning yangi bloklari (hujjat 20.1)."""
    goals = get_goals(conn, student_id)
    wk = weekly(conn, student_id)
    today_row = wk["days"][-1]
    ts = topic_stats(conn, student_id)
    nxt = conn.execute(
        "SELECT l.id,l.title FROM lessons l JOIN lesson_assignments la ON la.lesson_id=l.id "
        "JOIN group_members gm ON gm.group_id=la.group_id AND gm.student_id=? AND gm.left_at IS NULL "
        "WHERE l.status='published' AND NOT EXISTS (SELECT 1 FROM lesson_progress p WHERE p.lesson_id=l.id AND p.student_id=?) "
        "ORDER BY l.id LIMIT 1", (student_id, student_id)).fetchone()
    mk = conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='active'", (student_id,)).fetchone()[0]
    q = quests(conn, student_id, goals, today_row, mk)
    return {"goals": goals, "today": {"answered": today_row["answered"], "target": goals["daily_target"]},
            "readiness": readiness(conn, student_id, ts), "quests": q, "plan": study_plan(conn, student_id),
            "reviews_due": len(due_review_ids(conn, student_id)),
            "week": {**wk, "target": goals["weekly_target"]}, "streak": streak(conn, student_id),
            "mistakes_active": mk, "weak_topics": ts["weak"][:5],
            "continue_lesson": dict(nxt) if nxt else None}


# ----------------------------------------------------------------- yangi: tayyorlik, vazifalar, kalendar, saqlanganlar

def readiness(conn, student_id: int, ts: dict | None = None) -> dict:
    """Imtihonga tayyorlik bahosi 0–100: so'nggi 14 kun aniqligi (40%), mavzular qamrovi (30%),
    so'nggi imtihon/simulyator natijalari (20%), faol xatolar yuki (10%). XP'ga ta'sir qilmaydi."""
    ts = ts or topic_stats(conn, student_id)
    since = (date.fromisoformat(today()) - timedelta(days=13)).isoformat()
    act = _activity(conn, student_id, since)
    ans = sum(a for a, _ in act.values())
    cor = sum(c for _, c in act.values())
    acc = cor / ans if ans >= 10 else (cor / ans * ans / 10 if ans else 0)   # kam javob -> ishonch past
    topics = ts["topics"]
    total_topics = conn.execute("SELECT COUNT(*) FROM question_categories").fetchone()[0] or len(topics) or 1
    covered = sum(1 for t in topics if t["answered"] >= 3 and t["accuracy"] >= 70)
    cover = min(1.0, covered / total_topics)
    rows = conn.execute("SELECT score,total FROM test_attempts WHERE student_id=? AND status='scored' AND total>0 AND "
                        "(kind='exam' OR mode_label='simulator') ORDER BY submitted_at DESC LIMIT 3", (student_id,)).fetchall()
    exams = sum(r["score"] / r["total"] for r in rows) / len(rows) if rows else None
    mk = conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='active'", (student_id,)).fetchone()[0]
    backlog = max(0.0, 1 - mk / 30) if (ans or rows) else 0.0   # faolsiz o'quvchi 0 dan boshlaydi
    if exams is None:
        score = round(100 * (acc * 0.5 + cover * 0.375 + backlog * 0.125))   # imtihon yo'q: og'irliklar qayta taqsimlanadi
    else:
        score = round(100 * (acc * 0.4 + cover * 0.3 + exams * 0.2 + backlog * 0.1))
    score = max(0, min(100, score))
    label = "Boshlang'ich" if score < 40 else "Rivojlanmoqda" if score < 65 else "Deyarli tayyor" if score < 85 else "Imtihonga tayyor"
    tips = []
    if ans < 30:
        tips.append("So'nggi 2 haftada ko'proq savol yeching — baho aniqroq bo'ladi.")
    if ts["weak"]:
        tips.append(f"Eng zaif mavzu: {ts['weak'][0]['topic']} ({ts['weak'][0]['accuracy']}%).")
    if mk >= 10:
        tips.append(f"{mk} ta faol xato bor — «Xatolar ustida ishlash» rejimini sinang.")
    if exams is None:
        tips.append("Hali simulyator topshirmagansiz — imtihon sinovini sinab ko'ring.")
    return {"score": score, "label": label, "accuracy_14d": round(acc * 100), "answered_14d": ans,
            "topics_covered": covered, "topics_total": total_topics,
            "exam_avg": None if exams is None else round(exams * 100), "mistakes_active": mk, "tips": tips[:3]}


def quests(conn, student_id: int, goals: dict | None = None, today_row: dict | None = None, mistakes_active: int | None = None) -> list[dict]:
    """Kunlik vazifalar (XP bermaydi — faqat motivatsiya)."""
    goals = goals or get_goals(conn, student_id)
    d = today()
    if today_row is None:
        a, c = _activity(conn, student_id, d).get(d, (0, 0))
        today_row = {"answered": a}
    mk_today = conn.execute(
        "SELECT COUNT(*) FROM attempt_answers aa JOIN test_attempts ta ON ta.id=aa.attempt_id "
        "WHERE ta.student_id=? AND ta.mode_label='mistakes' AND date(aa.answered_at)=?", (student_id, d)).fetchone()[0]
    best = conn.execute(
        "SELECT MAX(100.0*score/total) FROM test_attempts WHERE student_id=? AND status='scored' AND total>=5 AND date(submitted_at)=?",
        (student_id, d)).fetchone()[0] or 0
    mk_target = 3 if (mistakes_active if mistakes_active is not None else 1) > 0 or mk_today else 0
    out = [{"key": "daily", "title": f"Bugun {goals['daily_target']} ta savolga javob bering",
            "progress": min(today_row["answered"], goals["daily_target"]), "target": goals["daily_target"]},
           {"key": "accuracy", "title": "Bitta testni 80% dan yuqori natija bilan tugating",
            "progress": 1 if best >= 80 else 0, "target": 1}]
    if mk_target:
        out.insert(1, {"key": "mistakes", "title": "3 ta xato savol ustida ishlang",
                       "progress": min(mk_today, 3), "target": 3})
    for x in out:
        x["done"] = x["progress"] >= x["target"]
    return out


def activity_calendar(conn, student_id: int, weeks: int = 12) -> dict:
    """GitHub uslubidagi kalendar: oxirgi N hafta, dushanbadan boshlab; daraja 0–4."""
    t = date.fromisoformat(today())
    start = t - timedelta(days=t.weekday() + 7 * (weeks - 1))
    act = _activity(conn, student_id, start.isoformat())
    days = []
    for i in range((t - start).days + 1):
        d = start + timedelta(days=i)
        a, c = act.get(d.isoformat(), (0, 0))
        lvl = 0 if a == 0 else 1 if a < 10 else 2 if a < 20 else 3 if a < 40 else 4
        days.append({"date": d.isoformat(), "answered": a, "correct": c, "level": lvl})
    return {"weeks": weeks, "start": start.isoformat(), "days": days, "active_days": sum(1 for x in days if x["answered"]),
            "total_answered": sum(x["answered"] for x in days)}


def bookmarked_ids(conn, student_id: int) -> list[int]:
    return [r[0] for r in conn.execute(
        "SELECT b.question_id FROM student_bookmarks b JOIN questions q ON q.id=b.question_id "
        "WHERE b.student_id=? AND q.status='published'", (student_id,))]


def list_bookmarks(conn, student_id: int) -> dict:
    items = []
    for r in conn.execute(
            "SELECT b.question_id,b.note,b.created_at,q.content,COALESCE(c.name,'Toifasiz') AS topic FROM student_bookmarks b "
            "JOIN questions q ON q.id=b.question_id LEFT JOIN question_categories c ON c.id=q.category_id "
            "WHERE b.student_id=? AND q.status='published' ORDER BY b.created_at DESC", (student_id,)):
        cj = json.loads(r["content"])
        items.append({"question_id": r["question_id"], "text": cj["text"], "topic": r["topic"],
                      "i18n": ({k: {"text": v["text"]} for k, v in (cj.get("i18n") or {}).items()} or None), "note": r["note"], "created_at": r["created_at"]})
    return {"items": items, "total": len(items)}


def save_bookmark(conn, student_id: int, qid: int, note: str | None = None) -> dict:
    q = conn.execute("SELECT id FROM questions WHERE id=? AND status='published'", (qid,)).fetchone()
    need(q, 404, "not_found", "Savol topilmadi.")
    note = (note or "").strip() or None
    with tx(conn):
        conn.execute("INSERT INTO student_bookmarks(student_id,question_id,note,created_at) VALUES (?,?,?,?) "
                     "ON CONFLICT(student_id,question_id) DO UPDATE SET note=excluded.note", (student_id, qid, note, utcnow()))
    return {"question_id": qid, "saved": True, "note": note}


def remove_bookmark(conn, student_id: int, qid: int) -> dict:
    with tx(conn):
        conn.execute("DELETE FROM student_bookmarks WHERE student_id=? AND question_id=?", (student_id, qid))
    return {"question_id": qid, "saved": False}


# ----------------------------------------------------------------- biletlar (REF-01)

def _can_publish(conn, role: str) -> bool:
    return role == "founder" or sysset.get(conn, "teacher_can_publish") == "1"


def _check_ticket_questions(conn, question_ids) -> list[int]:
    need(isinstance(question_ids, list) and 5 <= len(question_ids) <= 100, 422, "validation", "Bilet 5 tadan 100 tagacha savoldan iborat bo'lishi kerak.")
    ids: list[int] = []
    for q in question_ids:
        need(isinstance(q, int) and not isinstance(q, bool) and q not in ids, 422, "validation", "Savollar identifikatori noto'g'ri yoki takrorlangan.")
        ids.append(q)
    ok = conn.execute(f"SELECT COUNT(*) FROM questions WHERE status='published' AND id IN ({','.join('?' * len(ids))})", ids).fetchone()[0]
    need(ok == len(ids), 422, "validation", "Biletga faqat nashr qilingan savollarni kiritish mumkin.")
    return ids


def create_ticket(conn, actor_id: int, title: str, question_ids: list[int], category: str | None = None) -> dict:
    need((title or "").strip(), 422, "validation", "Bilet nomi kiritilishi shart.")
    ids = _check_ticket_questions(conn, question_ids)
    now = utcnow()
    with tx(conn):
        cur = conn.execute("INSERT INTO ticket_sets(title,category,created_by,created_at,updated_at) VALUES (?,?,?,?,?)",
                           (title.strip(), category, actor_id, now, now))
        conn.executemany("INSERT INTO ticket_questions(ticket_id,question_id,order_number) VALUES (?,?,?)",
                         [(cur.lastrowid, q, i) for i, q in enumerate(ids, 1)])
        audit.log(conn, actor_id, "ticket.create", "ticket", cur.lastrowid, after={"title": title, "questions": len(ids)})
    return {"id": cur.lastrowid, "status": "draft"}


def update_ticket(conn, actor_id: int, role: str, tid: int, title=None, category=None, question_ids=None) -> dict:
    ids = _check_ticket_questions(conn, question_ids) if question_ids is not None else None
    with tx(conn):
        r = conn.execute("SELECT * FROM ticket_sets WHERE id=?", (tid,)).fetchone()
        need(r, 404, "not_found", "Bilet topilmadi.")
        need(r["deleted_at"] is None, 409, "conflict", "Bilet korzinkada. Avval uni tiklang.")
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Faqat o'z biletingizni tahrirlay olasiz.")
            need(r["status"] in ("draft", "pending"), 409, "conflict", "Nashr qilingan biletni faqat Boshqaruvchi tahrirlaydi.")
        status = "draft" if r["status"] == "pending" else r["status"]
        conn.execute("UPDATE ticket_sets SET title=?,category=?,status=?,version=version+1,updated_at=? WHERE id=?",
                     ((title or r["title"]).strip(), category if category is not None else r["category"], status, utcnow(), tid))
        if ids is not None:
            conn.execute("DELETE FROM ticket_questions WHERE ticket_id=?", (tid,))
            conn.executemany("INSERT INTO ticket_questions(ticket_id,question_id,order_number) VALUES (?,?,?)",
                             [(tid, q, i) for i, q in enumerate(ids, 1)])
        audit.log(conn, actor_id, "ticket.update", "ticket", tid)
    return {"id": tid}


def set_ticket_status(conn, actor_id: int, role: str, tid: int, status: str) -> dict:
    need(status in ("draft", "pending", "published", "archived"), 422, "validation", "Noto'g'ri holat.")
    with tx(conn):
        r = conn.execute("SELECT * FROM ticket_sets WHERE id=?", (tid,)).fetchone()
        need(r, 404, "not_found", "Bilet topilmadi.")
        need(r["deleted_at"] is None, 409, "conflict", "Bilet korzinkada. Avval uni tiklang.")
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Bu bilet sizga tegishli emas.")
            need(status != "archived", 403, "forbidden", "Arxivlash faqat Boshqaruvchi uchun.")
            if status == "published":
                need(_can_publish(conn, role), 403, "approval_required", "Nashr qilish uchun Boshqaruvchi tasdig'i kerak.")
        if status == "published":
            bad = conn.execute("SELECT COUNT(*) FROM ticket_questions tq JOIN questions q ON q.id=tq.question_id "
                               "WHERE tq.ticket_id=? AND q.status!='published'", (tid,)).fetchone()[0]
            need(bad == 0, 409, "conflict", "Biletdagi barcha savollar nashr qilingan bo'lishi kerak.")
        conn.execute("UPDATE ticket_sets SET status=?, updated_at=? WHERE id=?", (status, utcnow(), tid))
        audit.log(conn, actor_id, f"ticket.{status}", "ticket", tid, before={"status": r["status"]}, after={"status": status})
        if status == "pending":
            ids = [x[0] for x in conn.execute("SELECT id FROM users WHERE role='founder' AND status='active'")]
            notify.push(conn, ids, "Bilet tasdig'ini kutmoqda", f"«{r['title']}» ko'rib chiqishni kutyapti.")
    return {"id": tid, "status": status}


def get_ticket(conn, tid: int) -> dict:
    r = conn.execute("SELECT * FROM ticket_sets WHERE id=?", (tid,)).fetchone()
    need(r, 404, "not_found", "Bilet topilmadi.")
    d = dict(r)
    d["question_ids"] = [x[0] for x in conn.execute("SELECT question_id FROM ticket_questions WHERE ticket_id=? ORDER BY order_number", (tid,))]
    d["questions"] = [{"id": x["id"], "text": json.loads(x["content"])["text"]} for x in conn.execute(
        "SELECT q.id,q.content FROM ticket_questions tq JOIN questions q ON q.id=tq.question_id WHERE tq.ticket_id=? ORDER BY tq.order_number", (tid,))]
    return d


def list_tickets_staff(conn, role: str, user_id: int, status: str | None = None, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    where, args = ["deleted_at IS NULL"], []
    if role != "founder":
        where.append("(status='published' OR created_by=?)"); args.append(user_id)
    if status:
        where.append("status=?"); args.append(status)
    sql = ("SELECT id,title,category,version,status,created_by,updated_at,"
           "(SELECT COUNT(*) FROM ticket_questions tq WHERE tq.ticket_id=ticket_sets.id) AS question_count FROM ticket_sets"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ? OFFSET ?")
    return [dict(r) for r in conn.execute(sql, (*args, limit, offset))]


def list_tickets_student(conn, student_id: int) -> list[dict]:
    out = []
    for r in conn.execute(
            "SELECT t.id,t.title,t.category,t.version,(SELECT COUNT(*) FROM ticket_questions tq WHERE tq.ticket_id=t.id) AS question_count "
            "FROM ticket_sets t WHERE t.status='published' AND t.deleted_at IS NULL ORDER BY COALESCE(t.number, 100000), t.id"):
        d = dict(r)
        best = conn.execute("SELECT MAX(score) AS best, COUNT(*) AS tries FROM test_attempts WHERE student_id=? AND ticket_id=? AND status='scored'",
                            (student_id, r["id"])).fetchone()
        d["best_score"], d["tries"] = best["best"], best["tries"]
        out.append(d)
    return out


# ----------------------------------------------------------------- yo'l belgilari kutubxonasi (REF-09)

def _sign_row(conn, r, detail=False) -> dict:
    d = {"id": r["id"], "group_name": r["group_name"], "code": r["code"], "name": r["name"], "meaning": r["meaning"],
         "status": r["status"], "media": media_svc.refs(conn, [r["media_id"]] if r["media_id"] else [])[:1] or None,
         "i18n": json.loads(r["i18n"]) if "i18n" in r.keys() and r["i18n"] else None}
    if d["media"]:
        d["media"] = d["media"][0]
    if detail:
        d["usage_note"] = r["usage_note"]
        sim = json.loads(r["similar_ids"] or "[]")
        d["similar_ids"] = sim
        d["similar"] = [_sign_row(conn, x) for x in conn.execute(
            f"SELECT * FROM road_signs WHERE status='published' AND id IN ({','.join('?' * len(sim))})", sim)] if sim else []
        d["question_ids"] = [x[0] for x in conn.execute("SELECT question_id FROM road_sign_questions WHERE sign_id=?", (r["id"],))]
    return d


def save_sign(conn, actor_id: int, sid: int | None, group_name: str, name: str, meaning: str, code=None, usage_note=None,
              similar_ids=None, media_id=None, question_ids=None, status: str = "draft") -> dict:
    need((group_name or "").strip() and (name or "").strip() and (meaning or "").strip(), 422, "validation",
         "Guruh, nom va ma'no kiritilishi shart.")
    need(status in ("draft", "published", "archived"), 422, "validation", "Noto'g'ri holat.")
    similar_ids = [int(x) for x in (similar_ids or [])]
    question_ids = [int(x) for x in (question_ids or [])]
    if media_id is not None:
        media_svc.question_ref(conn, media_id)   # mavjudligi va turi (rasm/GIF/video)
    with tx(conn):
        for q in question_ids:
            need(conn.execute("SELECT 1 FROM questions WHERE id=?", (q,)).fetchone(), 422, "validation", f"Savol #{q} topilmadi.")
        for x in similar_ids:
            need(x != sid and conn.execute("SELECT 1 FROM road_signs WHERE id=?", (x,)).fetchone(), 422, "validation", f"O'xshash belgi #{x} noto'g'ri.")
        now = utcnow()
        vals = (group_name.strip(), (code or "").strip() or None, name.strip(), meaning.strip(), (usage_note or "").strip() or None,
                json.dumps(similar_ids), media_id, status)
        if sid is None:
            cur = conn.execute("INSERT INTO road_signs(group_name,code,name,meaning,usage_note,similar_ids,media_id,status,created_by,created_at,updated_at)"
                               " VALUES (?,?,?,?,?,?,?,?,?,?,?)", (*vals, actor_id, now, now))
            sid = cur.lastrowid
        else:
            need(conn.execute("SELECT 1 FROM road_signs WHERE id=?", (sid,)).fetchone(), 404, "not_found", "Belgi topilmadi.")
            conn.execute("UPDATE road_signs SET group_name=?,code=?,name=?,meaning=?,usage_note=?,similar_ids=?,media_id=?,status=?,updated_at=? WHERE id=?",
                         (*vals, now, sid))
        conn.execute("DELETE FROM road_sign_questions WHERE sign_id=?", (sid,))
        conn.executemany("INSERT INTO road_sign_questions(sign_id,question_id) VALUES (?,?)", [(sid, q) for q in dict.fromkeys(question_ids)])
        audit.log(conn, actor_id, "sign.save", "road_sign", sid, after={"name": name, "status": status})
    return {"id": sid}


def list_signs(conn, staff: bool, group_name: str | None = None, q: str | None = None) -> dict:
    where, args = (["deleted_at IS NULL"], []) if staff else (["status='published'"], [])
    if group_name:
        where.append("group_name=?"); args.append(group_name)
    if q and q.strip():
        where.append("(name LIKE ? OR meaning LIKE ? OR code LIKE ?)"); args += [f"%{q.strip()}%"] * 3
    rows = conn.execute("SELECT * FROM road_signs" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY group_name, code, id", args).fetchall()
    groups = [r[0] for r in conn.execute("SELECT DISTINCT group_name FROM road_signs" + ("" if staff else " WHERE status='published'") + " ORDER BY 1")]
    return {"items": [_sign_row(conn, r) for r in rows], "groups": groups}


def get_sign(conn, sid: int, staff: bool = False) -> dict:
    r = conn.execute("SELECT * FROM road_signs WHERE id=?", (sid,)).fetchone()
    need(r and (staff or r["status"] == "published"), 404, "not_found", "Belgi topilmadi.")
    return _sign_row(conn, r, detail=True)


# ----------------------------------------------------------------- savol sifati (hujjat 20.5)

def set_review_required(conn, actor_id: int, qid: int, flag: bool) -> dict:
    """YHQ o'zgarganda savol 'review required' holatiga o'tadi va qayta tasdiqlanmaguncha imtihon simulyatsiyasidan chiqariladi."""
    with tx(conn):
        need(conn.execute("SELECT 1 FROM questions WHERE id=?", (qid,)).fetchone(), 404, "not_found", "Savol topilmadi.")
        if flag:
            conn.execute("UPDATE questions SET review_required=1 WHERE id=?", (qid,))
        else:
            conn.execute("UPDATE questions SET review_required=0, reviewer_id=?, reviewed_at=? WHERE id=?", (actor_id, utcnow(), qid))
        audit.log(conn, actor_id, "question.review_required" if flag else "question.review_done", "question", qid)
    return {"id": qid, "review_required": bool(flag)}
