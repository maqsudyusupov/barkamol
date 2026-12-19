"""Boshlang'ich ma'lumotlar: Boshqaruvchi akkaunti va NAMUNA imtihon profillari.

Namuna profillar (20 savol/25 daqiqa/18 va A1 uchun 16) v2.0 hujjatidan olingan va
rasmiy manba bilan tasdiqlanmagan — shuning uchun 'draft' holatda yaratiladi (v2.1, 1.3-band).

Ishga tushirish:  BAM_FOUNDER_USERNAME=... BAM_FOUNDER_PASSWORD=... python -m app.seed
"""
import os
import sys

from .config import get_settings
from .db import connect, init_db, tx, utcnow
from .security import hash_password
from .services import audit

SAMPLE_PROFILES = [
    ("NAMUNA: Standart nazariy imtihon", "B", 20, 1500, 18),
    ("NAMUNA: A1 toifa nazariy imtihon", "A1", 20, 1500, 16),
]


def seed(conn, founder_username: str, founder_password: str) -> None:
    now = utcnow()
    with tx(conn):
        if founder_username and not conn.execute("SELECT 1 FROM users WHERE role='founder'").fetchone():
            cur = conn.execute(
                "INSERT INTO users(username,password_hash,role,created_at,updated_at) VALUES (?,?, 'founder',?,?)",
                (founder_username, hash_password(founder_password), now, now))
            audit.log(conn, None, "founder.bootstrap", "user", cur.lastrowid, after={"username": founder_username})
        for name, cat, n, secs, thr in SAMPLE_PROFILES:
            if not conn.execute("SELECT 1 FROM exam_profiles WHERE name=?", (name,)).fetchone():
                conn.execute(
                    "INSERT INTO exam_profiles(name,category,question_count,duration_seconds,pass_threshold,"
                    "allowed_errors,source_note,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (name, cat, n, secs, thr, n - thr,
                     "", now, now))


def seed_developer(conn, username: str, password: str) -> None:
    """Birinchi Dasturchi akkaunti (boshqa hamma akkauntlar, jumladan Boshqaruvchi, undan yaratiladi)."""
    now = utcnow()
    with tx(conn):
        if not conn.execute("SELECT 1 FROM users WHERE role='developer'").fetchone():
            cur = conn.execute(
                "INSERT INTO users(username,password_hash,role,created_at,updated_at) VALUES (?,?, 'developer',?,?)",
                (username, hash_password(password), now, now))
            audit.log(conn, None, "developer.bootstrap", "user", cur.lastrowid, after={"username": username})


def main() -> None:
    dev, dpw = os.environ.get("BAM_DEVELOPER_USERNAME"), os.environ.get("BAM_DEVELOPER_PASSWORD")
    fnd, fpw = os.environ.get("BAM_FOUNDER_USERNAME"), os.environ.get("BAM_FOUNDER_PASSWORD")
    if not (dev and dpw) and not (fnd and fpw):
        sys.exit("BAM_DEVELOPER_USERNAME va BAM_DEVELOPER_PASSWORD (kamida 12 belgi) muhit o'zgaruvchilari kerak.")
    for name, pw in ((dev, dpw), (fnd, fpw)):
        if name and (not pw or len(pw) < 12):
            sys.exit("Dasturchi/Boshqaruvchi paroli kamida 12 belgidan iborat bo'lishi kerak.")
    conn = connect(get_settings().db_path)
    init_db(conn)
    if dev and dpw:
        seed_developer(conn, dev, dpw)
    if fnd and fpw:   # ixtiyoriy (eski o'rnatishlar bilan moslik): odatda Boshqaruvchi'ni Dasturchi panelidan yarating
        seed(conn, fnd, fpw)
    else:
        seed(conn, None, None)
    print("Tayyor: akkaunt(lar) va namuna imtihon profillari yaratildi.")


if __name__ == "__main__":
    main()
