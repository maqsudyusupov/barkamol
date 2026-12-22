"""Tizim sozlamalari. Spetsifikatsiya 17.1 dagi ochiq masalalar uchun Boshqaruvchi o'zgartira oladigan defaultlar."""
from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit

DEFAULTS = {
    "teacher_can_publish": "0",      # 0: ustoz testi/darsi Boshqaruvchi tasdig'ini kutadi; 1: mustaqil publish
    "attendance_edit_hours": "24",   # ustoz davomatni qayd etgandan keyin necha soat tahrirlay oladi
    "sim_question_count": "20",      # simulyator va standart testlar: savollar soni
    "sim_duration_seconds": "1500",  # umumiy vaqt (soniya); savol boshiga = vaqt / savollar soni
    "sim_pass_percent": "90",        # o'tish foizi
    "reminders_enabled": "1",        # Telegram eslatmalari (dars vaqti, to'lov, kunlik maqsad)
    "payment_reminder_days": "3",    # to'lov muddatidan necha kun oldin eslatish
}


def get_all(conn) -> dict:
    d = dict(DEFAULTS)
    for r in conn.execute("SELECT key, value FROM system_settings"):
        d[r["key"]] = r["value"]
    return d


def get(conn, key: str) -> str:
    return get_all(conn)[key]


def put(conn, actor_id: int, key: str, value) -> dict:
    value = str(value).strip()
    if key not in DEFAULTS:
        raise ServiceError(422, "validation", "Noma'lum sozlama.")
    if key == "teacher_can_publish" and value not in ("0", "1"):
        raise ServiceError(422, "validation", "Qiymat 0 yoki 1 bo'lishi kerak.")
    if key == "attendance_edit_hours" and not (value.isdigit() and 0 <= int(value) <= 720):
        raise ServiceError(422, "validation", "Soat 0 dan 720 gacha butun son bo'lishi kerak.")
    ranges = {"sim_question_count": (5, 100), "sim_duration_seconds": (60, 14400), "sim_pass_percent": (50, 100), "payment_reminder_days": (0, 30)}
    if key in ranges:
        lo, hi = ranges[key]
        if not (value.isdigit() and lo <= int(value) <= hi):
            raise ServiceError(422, "validation", f"Qiymat {lo} dan {hi} gacha butun son bo'lishi kerak.")
    if key == "reminders_enabled" and value not in ("0", "1"):
        raise ServiceError(422, "validation", "Qiymat 0 yoki 1 bo'lishi kerak.")
    with tx(conn):
        old = get(conn, key)
        conn.execute("INSERT INTO system_settings(key,value,updated_at,updated_by) VALUES (?,?,?,?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at, "
                     "updated_by=excluded.updated_by", (key, value, utcnow(), actor_id))
        audit.log(conn, actor_id, "settings.change", "setting", key, before={"value": old}, after={"value": value})
    return get_all(conn)
