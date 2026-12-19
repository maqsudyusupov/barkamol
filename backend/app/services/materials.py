"""Materiallar: konspekt, PDF, video, rasm/GIF to'plamlari (darsdan farqi: matn ixtiyoriy, fayllar asosiy).
Ish jarayoni darslar bilan bir xil: ustoz -> kutilmoqda -> Boshqaruvchi tasdiqlaydi -> guruhga biriktiriladi."""
from ..db import tx, utcnow
from . import audit, richtext, media as media_svc, notify
from . import blocks as blocks_svc
from . import settings as sysset
from .common import need, page
from .teacher_scope import ensure_teacher_group

STATUSES = ("draft", "pending", "published", "archived")


def _can_publish(conn, role: str) -> bool:
    return role == "founder" or sysset.get(conn, "teacher_can_publish") == "1"


def create(conn, actor_id: int, title: str, description: str | None = None, body: str | None = None,
           category: str | None = None, media_ids: list[int] | None = None, blocks: list | None = None) -> dict:
    need((title or "").strip(), 422, "validation", "Material sarlavhasi kiritilishi shart.")
    raw_blocks = None
    if blocks is not None:
        raw_blocks, body, ids = blocks_svc.prepare(conn, blocks)
        need(ids or body.strip(), 422, "validation", "Material mazmuni bo'sh bo'lmasligi kerak.")
    else:
        ids = media_svc.check_ids(conn, media_ids or [])
        body = richtext.prepare(body)
        need(ids or richtext.plain_text(body).strip(), 422, "validation", "Matn yoki kamida bitta fayl kerak.")
    now = utcnow()
    with tx(conn):
        cur = conn.execute("INSERT INTO materials(category,title,description,body,blocks,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                           (category, title.strip(), description, body, raw_blocks, actor_id, now, now))
        media_svc.set_links(conn, "material", cur.lastrowid, ids)
        audit.log(conn, actor_id, "material.create", "material", cur.lastrowid, after={"title": title})
    return {"id": cur.lastrowid, "status": "draft"}


def update(conn, actor_id: int, role: str, mid: int, media_ids: list[int] | None = None, blocks: list | None = None, **fields) -> dict:
    ids = media_svc.check_ids(conn, media_ids) if media_ids is not None else None
    raw_blocks = None
    if blocks is not None:
        raw_blocks, fields["body"], ids = blocks_svc.prepare(conn, blocks)
        need(ids or fields["body"].strip(), 422, "validation", "Material mazmuni bo'sh bo'lmasligi kerak.")
    with tx(conn):
        r = conn.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
        need(r, 404, "not_found", "Material topilmadi.")
        need(r["deleted_at"] is None, 409, "conflict", "Material korzinkada. Avval uni tiklang.")
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Faqat o'z materialingizni tahrirlay olasiz.")
            need(r["status"] in ("draft", "pending"), 409, "conflict", "Nashr qilingan materialni faqat Boshqaruvchi tahrirlaydi.")
        sets, args = [], []
        for k in ("title", "body", "category", "description"):
            if fields.get(k) is not None:
                sets.append(f"{k}=?"); args.append(richtext.prepare(fields[k]) if k == "body" else fields[k])
        if raw_blocks is not None:
            sets.append("blocks=?"); args.append(raw_blocks)
        status = "draft" if r["status"] == "pending" else r["status"]
        conn.execute(f"UPDATE materials SET {', '.join(sets + ['status=?', 'updated_at=?'])} WHERE id=?", (*args, status, utcnow(), mid))
        if ids is not None:
            media_svc.set_links(conn, "material", mid, ids)
        audit.log(conn, actor_id, "material.update", "material", mid)
    return {"id": mid}


def set_status(conn, actor_id: int, role: str, mid: int, status: str) -> dict:
    need(status in STATUSES, 422, "validation", "Noto'g'ri holat.")
    with tx(conn):
        r = conn.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
        need(r, 404, "not_found", "Material topilmadi.")
        need(r["deleted_at"] is None, 409, "conflict", "Material korzinkada. Avval uni tiklang.")
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Bu material sizga tegishli emas.")
            need(status != "archived", 403, "forbidden", "Arxivlash faqat Boshqaruvchi uchun.")
            if status == "published":
                need(_can_publish(conn, role), 403, "approval_required", "Nashr qilish uchun Boshqaruvchi tasdig'i kerak.")
        conn.execute("UPDATE materials SET status=?, updated_at=? WHERE id=?", (status, utcnow(), mid))
        audit.log(conn, actor_id, f"material.{status}", "material", mid, before={"status": r["status"]}, after={"status": status})
        if status == "pending":
            for (uid,) in conn.execute("SELECT id FROM users WHERE role='founder' AND status='active'").fetchall():
                notify.push(conn, [uid], "Material tasdig'ini kutmoqda", f"«{r['title']}» ko'rib chiqishni kutyapti.")
    return {"id": mid, "status": status}


def get(conn, mid: int) -> dict:
    r = conn.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
    need(r, 404, "not_found", "Material topilmadi.")
    d = blocks_svc.present_row(conn, dict(r), "material", mid)
    d["group_ids"] = [x[0] for x in conn.execute("SELECT group_id FROM material_assignments WHERE material_id=?", (mid,))]
    return d


def assign(conn, actor_id: int, role: str, mid: int, group_ids: list[int]) -> dict:
    need(isinstance(group_ids, list) and group_ids, 422, "validation", "Kamida bitta guruh tanlang.")
    with tx(conn):
        r = conn.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
        need(r, 404, "not_found", "Material topilmadi.")
        need(r["deleted_at"] is None, 409, "conflict", "Material korzinkada. Avval uni tiklang.")
        need(r["status"] == "published", 409, "conflict", "Faqat nashr qilingan materialni guruhga biriktirish mumkin.")
        for gid in group_ids:
            need(conn.execute("SELECT 1 FROM groups WHERE id=?", (gid,)).fetchone(), 404, "not_found", f"Guruh #{gid} topilmadi.")
            if role == "teacher":
                ensure_teacher_group(conn, actor_id, gid)
            if not conn.execute("INSERT OR IGNORE INTO material_assignments(material_id,group_id) VALUES (?,?)", (mid, gid)).rowcount:
                continue                                   # allaqachon biriktirilgan: qayta xabar yuborilmaydi
            students = [x[0] for x in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (gid,))]
            notify.push(conn, students, "Yangi material", f"«{r['title']}» materiali ochildi.")
        audit.log(conn, actor_id, "material.assign", "material", mid, after={"groups": group_ids})
    return {"id": mid, "groups": group_ids}


def list_staff(conn, role: str, user_id: int, status: str | None = None, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    where, args = ["deleted_at IS NULL"], []
    if role != "founder":
        where.append("(status='published' OR created_by=?)"); args.append(user_id)
    if status:
        where.append("status=?"); args.append(status)
    sql = ("SELECT id,category,title,description,status,created_by,updated_at,"
           "(SELECT COUNT(*) FROM media_links ml WHERE ml.owner_type='material' AND ml.owner_id=materials.id) AS files FROM materials"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ? OFFSET ?")
    return [dict(r) for r in conn.execute(sql, (*args, limit, offset))]


# ----- o'quvchi ko'rinishi

def _groups(conn, student_id: int) -> list[int]:
    return [r[0] for r in conn.execute("SELECT group_id FROM group_members WHERE student_id=? AND left_at IS NULL", (student_id,))]


def list_for_student(conn, student_id: int) -> list[dict]:
    gids = _groups(conn, student_id)
    if not gids:
        return []
    q = ",".join("?" * len(gids))
    return [dict(r) for r in conn.execute(
        f"SELECT DISTINCT m.id,m.category,m.title,m.description,m.updated_at FROM materials m "
        f"JOIN material_assignments ma ON ma.material_id=m.id WHERE m.status='published' AND ma.group_id IN ({q}) "
        f"ORDER BY m.id DESC", gids)]


def get_for_student(conn, student_id: int, mid: int) -> dict:
    gids = _groups(conn, student_id)
    r = None
    if gids:
        r = conn.execute(f"SELECT m.* FROM materials m JOIN material_assignments ma ON ma.material_id=m.id "
                         f"WHERE m.id=? AND m.status='published' AND ma.group_id IN ({','.join('?' * len(gids))}) LIMIT 1",
                         (mid, *gids)).fetchone()
    need(r, 404, "not_found", "Material topilmadi.")
    d = blocks_svc.present_row(conn, {k: r[k] for k in ("id", "title", "category", "description", "body", "blocks")}, "material", mid)
    return d
