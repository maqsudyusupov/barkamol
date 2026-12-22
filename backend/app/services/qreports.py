"""O-05: «Savolda muammo bor» — o'quvchi xabari, xodim triaji. Xabarlar XP/ballga ta'sir qilmaydi."""
import json
import sqlite3

from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit, learning, notify
from .common import need, page

REASONS = {"wrong_answer": "To'g'ri javob noto'g'ri", "unclear": "Savol tushunarsiz", "image": "Rasm bilan muammo", "typo": "Xato/imlo", "other": "Boshqa"}
AUTO_FLAG_AT = 3   # bir savolga 3 ta turli o'quvchi shikoyat qilsa, savol tekshiruvga qo'yiladi (simulyatordan chiqariladi, o'quvchilarga ko'rinishda qoladi)


def report(conn, student_id: int, question_id: int, reason: str, comment: str | None) -> dict:
    need(reason in REASONS, 422, "validation", "Sabab noto'g'ri.")
    comment = (comment or "").strip()[:500] or None
    q = conn.execute("SELECT id,status FROM questions WHERE id=?", (question_id,)).fetchone()
    need(q and q["status"] == "published", 404, "not_found", "Savol topilmadi.")
    flagged = False
    with tx(conn):
        try:
            cur = conn.execute("INSERT INTO question_reports(question_id,reporter_id,reason,comment,created_at) VALUES (?,?,?,?,?)",
                               (question_id, student_id, reason, comment, utcnow()))
        except sqlite3.IntegrityError:
            raise ServiceError(409, "conflict", "Bu savol haqida xabaringiz allaqachon ko'rib chiqilmoqda.")
        n = conn.execute("SELECT COUNT(DISTINCT reporter_id) FROM question_reports WHERE question_id=? AND status='open'", (question_id,)).fetchone()[0]
        if n >= AUTO_FLAG_AT:
            flagged = bool(conn.execute("UPDATE questions SET review_required=1 WHERE id=? AND review_required=0", (question_id,)).rowcount)
            if flagged:
                audit.log(conn, None, "question.auto_flag", "question", question_id, after={"reports": n})
    return {"id": cur.lastrowid, "auto_flagged": flagged}


def list_reports(conn, status: str = "open", limit=30, offset=0) -> dict:
    limit, offset = page(limit, offset)
    need(status in ("open", "resolved", "dismissed", "all"), 422, "validation", "Holat noto'g'ri.")
    where, args = ("", []) if status == "all" else ("WHERE r.status=?", [status])
    items = []
    for r in conn.execute(
            f"SELECT r.*,s.first_name,s.last_name,q.content,q.review_required,"
            f"(SELECT COUNT(*) FROM question_reports x WHERE x.question_id=r.question_id AND x.status='open') AS open_count "
            f"FROM question_reports r JOIN students s ON s.user_id=r.reporter_id JOIN questions q ON q.id=r.question_id {where} "
            f"ORDER BY open_count DESC,r.id DESC LIMIT ? OFFSET ?", (*args, limit, offset)):
        c = json.loads(r["content"])
        items.append({"id": r["id"], "question_id": r["question_id"], "text": c["text"], "reason": r["reason"], "reason_label": REASONS[r["reason"]],
                      "comment": r["comment"], "status": r["status"], "reporter": f"{r['last_name']} {r['first_name']}", "created_at": r["created_at"],
                      "open_count": r["open_count"], "review_required": bool(r["review_required"]), "resolution": r["resolution"]})
    return {"items": items, "open_total": conn.execute("SELECT COUNT(*) FROM question_reports WHERE status='open'").fetchone()[0]}


def handle(conn, actor_id: int, report_id: int, action: str, resolution: str | None = None, mark_review: bool = False) -> dict:
    """action: resolved | dismissed. Bir savolning barcha ochiq xabarlari birga yopiladi."""
    need(action in ("resolved", "dismissed"), 422, "validation", "Amal noto'g'ri.")
    r = conn.execute("SELECT * FROM question_reports WHERE id=?", (report_id,)).fetchone()
    need(r, 404, "not_found", "Xabar topilmadi.")
    resolution = (resolution or "").strip()[:500] or None
    now = utcnow()
    with tx(conn):
        rows = conn.execute("SELECT id,reporter_id FROM question_reports WHERE question_id=? AND status='open'", (r["question_id"],)).fetchall()
        conn.execute("UPDATE question_reports SET status=?,handled_by=?,handled_at=?,resolution=? WHERE question_id=? AND status='open'",
                     (action, actor_id, now, resolution, r["question_id"]))
        if action == "resolved":
            notify.push(conn, [x["reporter_id"] for x in rows], "Xabaringiz uchun rahmat",
                        "Savol bo'yicha xabaringiz ko'rib chiqildi" + (f": {resolution}" if resolution else "."))
        audit.log(conn, actor_id, f"question_report.{action}", "question", r["question_id"], after={"reports": len(rows), "resolution": resolution})
    if mark_review:
        learning.set_review_required(conn, actor_id, r["question_id"], True)
    return {"closed": len(rows)}
