import json
import sqlite3

from ..db import tx, utcnow
from . import audit, media as media_svc
from .common import need, page


def push(conn: sqlite3.Connection, user_ids, title: str, body: str = "", media_ids=None, kind: str | None = None) -> None:
    """Chaqiruvchining tranzaksiyasi ichida ishlatiladi."""
    now = utcnow()
    mj = media_svc.dumps_ids(media_ids) if media_ids else None
    conn.executemany("INSERT INTO notifications(user_id,title,body,created_at,media_ids,kind) VALUES (?,?,?,?,?,?)",
                     [(u, title, body, now, mj, kind) for u in set(user_ids)])


def list_for(conn, user_id: int, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    out = []
    for r in conn.execute("SELECT id,title,body,is_read,created_at,media_ids FROM notifications WHERE user_id=? "
                          "ORDER BY id DESC LIMIT ? OFFSET ?", (user_id, limit, offset)):
        d = dict(r)
        d["media"] = media_svc.refs(conn, json.loads(d.pop("media_ids") or "[]"))
        out.append(d)
    return out


def unread(conn, user_id: int) -> int:
    return conn.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0", (user_id,)).fetchone()[0]


def mark_read(conn, user_id: int, notification_id: int | None = None) -> None:
    with tx(conn):
        if notification_id is None:
            conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))
        else:
            conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=? AND id=?", (user_id, notification_id))


def announce(conn, actor_id: int, title: str, body: str, branch_id: int | None = None, media_ids=None) -> dict:
    need((title or "").strip() and (body or "").strip(), 422, "validation", "E'lon sarlavhasi va matni kiritilishi shart.")
    ids_m = media_svc.check_ids(conn, media_ids or [], 5)
    sql = ("SELECT u.id FROM users u JOIN students s ON s.user_id=u.id "
           "WHERE u.role='student' AND u.status='active'")
    args: list = []
    if branch_id:
        sql += " AND EXISTS (SELECT 1 FROM enrollments e WHERE e.student_id=u.id AND e.branch_id=? AND e.status='active')"
        args.append(branch_id)
    with tx(conn):
        cur = conn.execute("INSERT INTO announcements(branch_id,title,body,published_by,published_at) VALUES (?,?,?,?,?)",
                           (branch_id, title.strip(), body.strip(), actor_id, utcnow()))
        media_svc.set_links(conn, "announcement", cur.lastrowid, ids_m)
        ids = [r[0] for r in conn.execute(sql, args)]
        push(conn, ids, title.strip(), body.strip(), ids_m, kind="announcement")
        audit.log(conn, actor_id, "announcement.publish", "announcement", cur.lastrowid,
                  after={"title": title, "recipients": len(ids)})
    return {"id": cur.lastrowid, "recipients": len(ids)}


def message_group(conn, teacher_id: int, group_id: int, title: str, body: str, media_ids=None) -> dict:
    """Ustoz o'z guruhi o'quvchilariga xabar (rasm/GIF/video bilan) yuboradi."""
    from .teacher_scope import ensure_teacher_group
    need((title or "").strip() and (body or "").strip(), 422, "validation", "Xabar sarlavhasi va matni kiritilishi shart.")
    ids_m = media_svc.check_ids(conn, media_ids or [], 5)
    ensure_teacher_group(conn, teacher_id, group_id)
    with tx(conn):
        students = [r[0] for r in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (group_id,))]
        push(conn, students, title.strip(), body.strip(), ids_m, kind="message")
        audit.log(conn, teacher_id, "message.group", "group", group_id, after={"title": title, "recipients": len(students)})
    return {"recipients": len(students)}
