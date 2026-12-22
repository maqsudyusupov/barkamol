"""Ustoz uchun: guruh xatolarini ko'rish va o'quvchilar bilan birga test yechish (mashq).
Mashq SAQLANMAYDI: ustoz o'quvchi emas, shuning uchun reyting, ball, medal va statistikaga hech narsa yozilmaydi.
Savollar ro'yxati olinadi, javob tekshiruvi esa har savol uchun alohida so'raladi."""
import json
import random

from ..errors import ServiceError
from .common import need
from .teacher_scope import ensure_teacher_group, ensure_teacher_student


def _public(r) -> dict:
    c = json.loads(r["content"])
    return {"question_id": r["id"], "text": c["text"], "media": c.get("media"), "options": c["options"],
            "multi": len(c["correct"]) > 1, "topic": r["topic"] if "topic" in r.keys() else None}


_Q = ("SELECT q.id,q.content,COALESCE(c.name,'Toifasiz') AS topic FROM questions q "
      "LEFT JOIN question_categories c ON c.id=q.category_id ")


def question_view(conn, teacher_id: int, group_id: int, qid: int) -> dict:
    """Guruhdagi eng ko'p xato savolni to'liq ko'rish: to'g'ri javob, izoh va kim xato qilgani."""
    ensure_teacher_group(conn, teacher_id, group_id)
    r = conn.execute(_Q + "WHERE q.id=?", (qid,)).fetchone()
    need(r, 404, "not_found", "Savol topilmadi.")
    c = json.loads(r["content"])
    who = [dict(x) for x in conn.execute(
        "SELECT s.user_id AS id,s.first_name,s.last_name,m.wrong_count,m.status FROM student_mistakes m JOIN students s ON s.user_id=m.student_id "
        "WHERE m.question_id=? AND m.student_id IN (SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL) "
        "ORDER BY m.status='active' DESC, m.wrong_count DESC, s.last_name", (qid, group_id))]
    return {"question_id": qid, "text": c["text"], "media": c.get("media"), "options": c["options"], "correct": c["correct"],
            "explanation": c.get("explanation", ""), "topic": r["topic"], "students": who}


def start(conn, teacher_id: int, source: str, group_id: int | None, student_id: int | None, ticket_id: int | None,
          category_ids: list[int] | None, count: int, question_id: int | None = None) -> dict:
    count = max(1, min(int(count or 10), 40))
    rows = []
    if source == "group_mistakes":
        need(group_id, 422, "validation", "Guruh tanlanmagan.")
        ensure_teacher_group(conn, teacher_id, group_id)
        rows = conn.execute(
            _Q + "JOIN (SELECT m.question_id,COUNT(*) n,SUM(m.wrong_count) w FROM student_mistakes m WHERE m.status='active' "
            "AND m.student_id IN (SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL) GROUP BY m.question_id) t ON t.question_id=q.id "
            "ORDER BY t.n DESC, t.w DESC LIMIT ?", (group_id, count)).fetchall()
    elif source == "question":
        need(group_id and question_id, 422, "validation", "Guruh va savol tanlanmagan.")
        ensure_teacher_group(conn, teacher_id, group_id)
        rows = conn.execute(_Q + "WHERE q.id=?", (question_id,)).fetchall()
    elif source == "student_mistakes":
        need(student_id, 422, "validation", "O'quvchi tanlanmagan.")
        ensure_teacher_student(conn, teacher_id, student_id)
        rows = conn.execute(
            _Q + "JOIN student_mistakes m ON m.question_id=q.id WHERE m.student_id=? AND m.status='active' "
            "ORDER BY m.wrong_count DESC, m.last_wrong_at DESC LIMIT ?", (student_id, count)).fetchall()
    elif source == "ticket":
        need(ticket_id, 422, "validation", "Bilet tanlanmagan.")
        t = conn.execute("SELECT id FROM ticket_sets WHERE id=? AND status='published' AND deleted_at IS NULL", (ticket_id,)).fetchone()
        need(t, 404, "not_found", "Bilet topilmadi.")
        rows = conn.execute(_Q + "JOIN ticket_questions tq ON tq.question_id=q.id WHERE tq.ticket_id=? ORDER BY tq.order_number", (ticket_id,)).fetchall()
    elif source == "bank":
        sql, args = _Q + "WHERE q.status='published'", []
        if category_ids:
            ids = [int(x) for x in category_ids][:50]
            sql += f" AND q.category_id IN ({','.join('?' * len(ids))})"; args += ids
        pool = conn.execute(sql, args).fetchall()
        rows = random.sample(pool, min(count, len(pool)))
    else:
        raise ServiceError(422, "validation", "Noto'g'ri manba.")
    need(rows, 409, "not_enough_questions", "Bu manba bo'yicha savol topilmadi.")
    return {"questions": [_public(r) for r in rows], "total": len(rows)}


def check(conn, question_id: int, selected: list) -> dict:
    r = conn.execute("SELECT content FROM questions WHERE id=?", (question_id,)).fetchone()
    need(r, 404, "not_found", "Savol topilmadi.")
    c = json.loads(r["content"])
    sel = [str(s) for s in selected]
    need(sel and set(sel) <= {o["key"] for o in c["options"]} and len(set(sel)) == len(sel), 422, "validation", "Noto'g'ri variant tanlandi.")
    return {"is_correct": set(sel) == set(c["correct"]), "correct": c["correct"], "explanation": c.get("explanation", ""), "option_notes": c.get("option_notes") or {}}
