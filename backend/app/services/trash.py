"""Korzinka: o'chirilgan savol, test, dars, material, bilet va yo'l belgilari.

* "O'chirish" = yumshoq o'chirish: element status='archived' bo'ladi (o'quvchilarga ko'rinmaydi), deleted_at/deleted_by/prev_status yoziladi.
* Ustoz faqat o'z elementini o'chiradi/tiklaydi; Boshqaruvchi va Dasturchi — hammasini.
* Butunlay o'chirish (purge) FAQAT Dasturchi. Natijalar tarixida ishlatilgan savol/test butunlay o'chirilmaydi (tarix saqlanadi).
"""
import json
import sqlite3

from ..db import tx, utcnow
from . import audit
from ..errors import ServiceError
from .common import need

# kind -> (jadval, sarlavha ustuni yoki None)
KINDS = {
    "question": ("questions", None),
    "test": ("test_collections", "title"),
    "lesson": ("lessons", "title"),
    "material": ("materials", "title"),
    "ticket": ("ticket_sets", "title"),
    "sign": ("road_signs", "name"),
    "branch": ("branches", "name"),
    "course": ("courses", "name"),
    "group": ("groups", "name"),
}
STRUCTURE = ("branch", "course", "group")   # tuzilma elementlarini faqat Boshqaruvchi/Dasturchi boshqaradi
LABEL = {"question": "Savol", "test": "Test", "lesson": "Dars", "material": "Material", "ticket": "Bilet", "sign": "Yo'l belgisi", "branch": "Filial", "course": "Kurs", "group": "Guruh"}


def _row(conn, kind: str, item_id: int):
    need(kind in KINDS, 422, "validation", "Noto'g'ri tur.")
    r = conn.execute(f"SELECT * FROM {KINDS[kind][0]} WHERE id=?", (item_id,)).fetchone()
    need(r, 404, "not_found", f"{LABEL[kind]} topilmadi.")
    return r


def _own_or_manager(r, actor_id: int, role: str, kind: str = "") -> None:
    if kind in STRUCTURE:
        need(role == "founder", 403, "forbidden", "Filial, kurs va guruhlarni faqat Boshqaruvchi yoki Dasturchi boshqaradi.")
    elif role != "founder":   # founder (va undan o'tkazilgan developer) — hammasi; ustoz — faqat o'zinikini
        need(r["created_by"] == actor_id, 403, "forbidden", "Faqat o'zingiz yaratgan elementni boshqara olasiz.")


def _structure_guard(conn, kind: str, item_id: int) -> None:
    """Faol o'quvchi yoki ichki element qolgan bo'lsa, tuzilma elementi o'chirilmaydi (ma'lumot yo'qolmasligi uchun)."""
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    if kind == "group":
        n = one("SELECT COUNT(*) FROM group_members WHERE group_id=? AND left_at IS NULL", item_id)
        need(n == 0, 409, "in_use", f"Guruhda {n} ta faol o'quvchi bor. Avval ularni boshqa guruhga ko'chiring.")
    elif kind == "course":
        n = one("SELECT COUNT(*) FROM enrollments WHERE course_id=? AND status='active'", item_id)
        need(n == 0, 409, "in_use", f"Kursda {n} ta faol o'quvchi bor.")
        n = one("SELECT COUNT(*) FROM groups WHERE course_id=? AND deleted_at IS NULL", item_id)
        need(n == 0, 409, "in_use", f"Kursga {n} ta guruh biriktirilgan. Avval guruhlarni o'chiring yoki boshqa kursga o'tkazing.")
    elif kind == "branch":
        n = one("SELECT COUNT(*) FROM groups WHERE branch_id=? AND deleted_at IS NULL", item_id)
        need(n == 0, 409, "in_use", f"Filialda {n} ta guruh bor. Avval guruhlarni o'chiring.")
        n = one("SELECT COUNT(*) FROM enrollments WHERE branch_id=? AND status='active'", item_id)
        need(n == 0, 409, "in_use", f"Filialda {n} ta faol o'quvchi bor.")


def _restore_guard(conn, kind: str, r) -> None:
    if kind == "group":
        b = conn.execute("SELECT deleted_at FROM branches WHERE id=?", (r["branch_id"],)).fetchone()
        need(b and b["deleted_at"] is None, 409, "conflict", "Guruhning filiali o'chirilgan. Avval filialni tiklang.")
        if r["course_id"]:
            c = conn.execute("SELECT deleted_at FROM courses WHERE id=?", (r["course_id"],)).fetchone()
            need(c and c["deleted_at"] is None, 409, "conflict", "Guruhning kursi o'chirilgan. Avval kursni tiklang.")


def delete_item(conn, actor_id: int, role: str, kind: str, item_id: int) -> dict:
    with tx(conn):
        r = _row(conn, kind, item_id)
        _own_or_manager(r, actor_id, role, kind)
        need(r["deleted_at"] is None, 409, "conflict", "Bu element allaqachon korzinkada.")
        _structure_guard(conn, kind, item_id)
        conn.execute(f"UPDATE {KINDS[kind][0]} SET prev_status=status, status='archived', deleted_at=?, deleted_by=? WHERE id=?",
                     (utcnow(), actor_id, item_id))
        audit.log(conn, actor_id, f"{kind}.trash", kind, item_id, before={"status": r["status"]})
    return {"id": item_id, "kind": kind, "deleted": True}


def restore_item(conn, actor_id: int, role: str, kind: str, item_id: int) -> dict:
    with tx(conn):
        r = _row(conn, kind, item_id)
        _own_or_manager(r, actor_id, role, kind)
        need(r["deleted_at"] is not None, 409, "conflict", "Bu element korzinkada emas.")
        _restore_guard(conn, kind, r)
        prev = r["prev_status"] or "draft"
        conn.execute(f"UPDATE {KINDS[kind][0]} SET status=?, deleted_at=NULL, deleted_by=NULL, prev_status=NULL WHERE id=?", (prev, item_id))
        audit.log(conn, actor_id, f"{kind}.restore", kind, item_id, after={"status": prev})
    return {"id": item_id, "kind": kind, "status": prev}


def _title(kind: str, r) -> str:
    col = KINDS[kind][1]
    if col:
        return r[col]
    return json.loads(r["content"])["text"][:120]


def list_trash(conn, actor_id: int, role: str, kind: str | None = None) -> list[dict]:
    out = []
    for k, (table, _) in KINDS.items():
        if kind and kind != k:
            continue
        if k in STRUCTURE and role != "founder":
            continue
        sql = (f"SELECT t.*, u.username AS deleted_by_name FROM {table} t LEFT JOIN users u ON u.id=t.deleted_by WHERE t.deleted_at IS NOT NULL")
        args: list = []
        if role != "founder":
            sql += " AND t.created_by=?"; args.append(actor_id)
        for r in conn.execute(sql, args):
            out.append({"kind": k, "kind_label": LABEL[k], "id": r["id"], "title": _title(k, r), "prev_status": r["prev_status"],
                        "deleted_at": r["deleted_at"], "deleted_by": r["deleted_by_name"], "created_by": r["created_by"] if "created_by" in r.keys() else None})
    out.sort(key=lambda x: x["deleted_at"], reverse=True)
    return out


def purge_item(conn, actor_id: int, kind: str, item_id: int) -> dict:
    """Butunlay o'chirish — faqat Dasturchi (router developer_only bilan himoyalaydi). Faqat korzinkadagi elementlar."""
    with tx(conn):
        r = _row(conn, kind, item_id)
        need(r["deleted_at"] is not None, 409, "conflict", "Avval element korzinkaga tushishi kerak.")
        one = lambda sql, *a: conn.execute(sql, a).fetchone() is not None
        if kind == "question":
            need(not one("SELECT 1 FROM attempt_questions WHERE question_id=?", item_id) and not one("SELECT 1 FROM battle_questions WHERE question_id=?", item_id), 409, "in_use",
                 "Bu savol o'quvchilar natijalarida ishlatilgan: tarixni saqlash uchun butunlay o'chirib bo'lmaydi.")
            for t in ("test_questions", "ticket_questions", "road_sign_questions", "student_mistakes", "question_attempt_stats"):
                conn.execute(f"DELETE FROM {t} WHERE question_id=?", (item_id,))
        elif kind == "test":
            need(not one("SELECT 1 FROM test_attempts WHERE test_id=?", item_id) and not one("SELECT 1 FROM battles WHERE test_id=?", item_id), 409, "in_use",
                 "Bu test bo'yicha natijalar mavjud: tarixni saqlash uchun butunlay o'chirib bo'lmaydi.")
            conn.execute("DELETE FROM test_assignments WHERE test_id=?", (item_id,))
            conn.execute("DELETE FROM test_questions WHERE test_id=?", (item_id,))
            conn.execute("UPDATE lessons SET mini_test_id=NULL WHERE mini_test_id=?", (item_id,))
        elif kind == "lesson":
            conn.execute("DELETE FROM lesson_progress WHERE lesson_id=?", (item_id,))
            conn.execute("DELETE FROM lesson_assignments WHERE lesson_id=?", (item_id,))
            conn.execute("DELETE FROM media_links WHERE owner_type='lesson' AND owner_id=?", (item_id,))
        elif kind == "material":
            conn.execute("DELETE FROM material_assignments WHERE material_id=?", (item_id,))
            conn.execute("DELETE FROM media_links WHERE owner_type='material' AND owner_id=?", (item_id,))
        elif kind == "ticket":
            conn.execute("UPDATE test_attempts SET ticket_id=NULL WHERE ticket_id=?", (item_id,))   # natijalar tarixi saqlanadi
            conn.execute("DELETE FROM ticket_questions WHERE ticket_id=?", (item_id,))
        elif kind == "sign":
            conn.execute("DELETE FROM road_sign_questions WHERE sign_id=?", (item_id,))
        elif kind in STRUCTURE:
            # tarixiy yozuvlar (to'lov, davomat, yozilish) bog'langan bo'lsa FK xatosi -> 'in_use'
            if kind == "group":
                conn.execute("DELETE FROM teacher_groups WHERE group_id=?", (item_id,))
                conn.execute("DELETE FROM group_members WHERE group_id=?", (item_id,))
            elif kind == "course":
                conn.execute("DELETE FROM course_prices WHERE course_id=?", (item_id,))
            try:
                conn.execute(f"DELETE FROM {KINDS[kind][0]} WHERE id=?", (item_id,))
            except sqlite3.IntegrityError:
                raise ServiceError(409, "in_use", "Bu element tarixiy yozuvlarda (yozilish, to'lov, davomat) ishlatilgan: butunlay o'chirib bo'lmaydi.")
        conn.execute(f"DELETE FROM {KINDS[kind][0]} WHERE id=?", (item_id,))
        audit.log(conn, actor_id, f"{kind}.purge", kind, item_id, before={"title": _title(kind, r)})
    return {"id": item_id, "kind": kind, "purged": True}


def purge_all(conn, actor_id: int) -> dict:
    """Korzinkani tozalash: butunlay o'chirib bo'ladiganlarni o'chiradi, tarixda ishlatilganlarini qoldiradi."""
    done = kept = 0
    for it in list_trash(conn, actor_id, "founder"):
        try:
            purge_item(conn, actor_id, it["kind"], it["id"]); done += 1
        except Exception as e:   # in_use
            if getattr(e, "code", "") != "in_use":
                raise
            kept += 1
    return {"purged": done, "kept": kept}
