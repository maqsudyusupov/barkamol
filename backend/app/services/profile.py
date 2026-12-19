"""Profil: shaxsiy ma'lumotlar (faqat o'qish) va profil rasmi (o'quvchi/ustoz/Boshqaruvchi/Dasturchi o'zi boshqaradi).
Shaxsiy ma'lumotlarni o'zgartirish huquqi faqat Boshqaruvchi/Dasturchi'da (Foydalanuvchilar bo'limi orqali)."""
import os

from ..db import tx, utcnow
from . import audit, media
from .common import need

AVATAR_MAX = 2 * 1024 * 1024
AVATAR_KINDS = ("image",)     # GIF/video/PDF emas: profil rasmi oddiy rasm


def avatar_url(av) -> str | None:
    return media.url_of(av) if av else None


def brief(conn, user_id: int) -> dict:
    """Menyu va /auth/me uchun qisqa ma'lumot."""
    r = conn.execute("SELECT u.avatar_media_id AS av, COALESCE(s.first_name,t.first_name,u.first_name) AS fn, COALESCE(s.last_name,t.last_name,u.last_name) AS ln "
                     "FROM users u LEFT JOIN students s ON s.user_id=u.id LEFT JOIN teachers t ON t.user_id=u.id WHERE u.id=?", (user_id,)).fetchone()
    return {"first_name": r["fn"], "last_name": r["ln"], "avatar": avatar_url(r["av"])} if r else {}


def get_profile(conn, user_id: int) -> dict:
    u = conn.execute("SELECT u.id,u.username,u.role,u.status,u.created_at,u.avatar_media_id AS av,"
                     " COALESCE(s.first_name,t.first_name,u.first_name) AS first_name, COALESCE(s.last_name,t.last_name,u.last_name) AS last_name,"
                     " COALESCE(s.phone,t.phone,u.phone) AS phone, COALESCE(s.birth_date,t.birth_date) AS birth_date, s.course_start_date, t.specialization "
                     "FROM users u LEFT JOIN students s ON s.user_id=u.id LEFT JOIN teachers t ON t.user_id=u.id WHERE u.id=?", (user_id,)).fetchone()
    need(u, 404, "not_found", "Foydalanuvchi topilmadi.")
    d = {k: u[k] for k in ("id", "username", "role", "status", "first_name", "last_name", "phone", "birth_date", "course_start_date", "specialization")}
    d["created_at"] = u["created_at"]
    d["avatar"] = avatar_url(u["av"])
    d["enrollment"] = None
    d["groups"] = []
    if u["role"] == "student":
        e = conn.execute("SELECT c.name AS course,b.name AS branch,g.name AS grp,e.start_date FROM enrollments e JOIN courses c ON c.id=e.course_id "
                         "JOIN branches b ON b.id=e.branch_id LEFT JOIN groups g ON g.id=e.group_id WHERE e.student_id=? AND e.status='active' "
                         "ORDER BY e.id DESC LIMIT 1", (user_id,)).fetchone()
        d["enrollment"] = dict(e) if e else None
    elif u["role"] == "teacher":
        d["groups"] = [r[0] for r in conn.execute("SELECT g.name FROM groups g JOIN teacher_groups tg ON tg.group_id=g.id "
                                                  "WHERE tg.teacher_id=? AND tg.ended_at IS NULL AND g.deleted_at IS NULL", (user_id,))]
    return d


def set_avatar(conn, media_dir: str, user_id: int, filename: str, data: bytes) -> dict:
    need(len(data) <= AVATAR_MAX, 413, "too_large", "Profil rasmi 2 MB dan oshmasligi kerak.")
    info = media.sniff(data[:32])
    need(info and info[0] in AVATAR_KINDS, 415, "unsupported_media", "Profil rasmi uchun JPG, PNG yoki WebP yuklang.")
    ref = media.save(conn, media_dir, user_id, filename or "profil", data, alt_text="Profil rasmi")
    with tx(conn):
        conn.execute("UPDATE users SET avatar_media_id=?,updated_at=? WHERE id=?", (ref["id"], utcnow(), user_id))
        audit.log(conn, user_id, "profile.avatar_set", "user", user_id)
    return get_profile(conn, user_id)


def remove_avatar(conn, user_id: int) -> dict:
    with tx(conn):
        conn.execute("UPDATE users SET avatar_media_id=NULL,updated_at=? WHERE id=?", (utcnow(), user_id))
        audit.log(conn, user_id, "profile.avatar_remove", "user", user_id)
    return get_profile(conn, user_id)
