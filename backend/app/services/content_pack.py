"""Kontent paketi: maktabga topshiriladigan savollar, testlar, biletlar, darslar, materiallar, yo'l belgilari va ularning media fayllari.

Kontent bazasi (content.db) akkaunt bazasidan alohida, shuning uchun paket = content.db nusxasi + media fayllari (zip).
Paketga akkaunt ma'lumoti KIRMAYDI: foydalanuvchi identifikatorlari (created_by …) tozalanadi, avatar/e'lon rasmlari tashlab ketiladi.
"""
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile

from .. import APP_VERSION
from ..db import connect, init_db, utcnow
from ..errors import ServiceError

_NULL_COLS = {   # paketga tushmasligi kerak bo'lgan "kim yaratgan" ustunlari
    "questions": ("created_by", "reviewer_id"), "test_collections": ("created_by",), "lessons": ("created_by",),
    "materials": ("created_by",), "ticket_sets": ("created_by",), "road_signs": ("created_by",),
    "media_assets": ("uploaded_by",), "help_page": ("updated_by",),
}


def _fail(msg: str):
    raise ServiceError(400, "content_pack", msg)


def _qmedia_id(content_json: str):
    m = json.loads(content_json).get("media")
    return m.get("id") if isinstance(m, dict) else m if isinstance(m, int) else None


def export_pack(cfg, out_zip: str) -> dict:
    """Ishlab turgan tizimdan ham xavfsiz: izchil nusxa (SQLite backup) olinadi, tozalanadi va zip qilinadi."""
    conn = connect(cfg.db_path); init_db(conn)
    try:
        avatars = {r[0] for r in conn.execute("SELECT avatar_media_id FROM users WHERE avatar_media_id IS NOT NULL")}
        popup_media = {r[0] for r in conn.execute("SELECT media_id FROM popups WHERE media_id IS NOT NULL")}
        cpath = next(r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "content")
        conn.execute("PRAGMA content.wal_checkpoint(PASSIVE)")
        tmp = tempfile.mkdtemp()
        try:
            snap = os.path.join(tmp, "content.db")
            src = sqlite3.connect(cpath); dst = sqlite3.connect(snap)
            src.backup(dst); src.close()
            dst.row_factory = sqlite3.Row
            for t, cols in _NULL_COLS.items():
                dst.execute(f"UPDATE {t} SET " + ",".join(f"{c}=NULL" for c in cols))
            keep = {r[0] for r in dst.execute("SELECT media_id FROM media_links WHERE owner_type IN ('lesson','material')")}
            keep |= {r[0] for r in dst.execute("SELECT media_id FROM road_signs WHERE media_id IS NOT NULL")}
            keep |= {m for (c,) in dst.execute("SELECT content FROM questions") if (m := _qmedia_id(c))}
            drop = (avatars | popup_media) - keep
            dst.execute("DELETE FROM media_links WHERE owner_type='announcement'")
            for i in drop:
                dst.execute("DELETE FROM media_assets WHERE id=?", (i,))
            dst.commit(); dst.execute("VACUUM")
            files = [r["path"] for r in dst.execute("SELECT DISTINCT path FROM media_assets")]
            counts = {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("questions", "test_collections", "ticket_sets", "lessons", "materials", "road_signs", "media_assets")}
            dst.close()
            os.makedirs(os.path.dirname(os.path.abspath(out_zip)) or ".", exist_ok=True)
            with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(snap, "content.db")
                missing = 0
                for rel in files:
                    full = os.path.join(cfg.media_dir, rel)
                    if os.path.isfile(full):
                        z.write(full, "media/" + rel.replace("\\", "/"))
                    else:
                        missing += 1
                z.writestr("manifest.json", json.dumps({"app_version": APP_VERSION, "created_at": utcnow(), "counts": counts,
                                                        "media_files": len(files) - missing, "media_missing": missing}, indent=2))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return {"counts": counts, "media_files": len(files) - missing, "media_missing": missing, "path": out_zip}
    finally:
        conn.close()


def import_pack(cfg, zip_path: str, force: bool = False) -> dict:
    """Kontent bazasini paket bilan ALMASHTIRADI (eskisi zaxiralanadi). Xizmat to'xtatilgan holatda, yangi o'rnatishda ishlating:
    akkaunt bazasida urinish/topshiriq bo'lsa, ularning savol/test identifikatorlari buziladi — shuning uchun --force talab qilinadi."""
    if not zipfile.is_zipfile(zip_path):
        _fail("Paket (zip) buzilgan yoki zip emas.")
    z = zipfile.ZipFile(zip_path)
    names = set(z.namelist())
    if "content.db" not in names or "manifest.json" not in names:
        _fail("Bu kontent paketi emas (content.db yoki manifest.json yo'q).")
    for n in names:
        if n.startswith("/") or ".." in n.split("/"):
            _fail("Paket ichida xavfli yo'l bor.")
    conn = connect(cfg.db_path); init_db(conn)
    try:
        used = conn.execute("SELECT (SELECT COUNT(*) FROM test_attempts)+(SELECT COUNT(*) FROM test_assignments)"
                            "+(SELECT COUNT(*) FROM lesson_assignments)+(SELECT COUNT(*) FROM material_assignments)").fetchone()[0]
        cpath = next(r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "content")
    finally:
        conn.close()
    if used and not force:
        _fail("Akkaunt bazasida urinishlar yoki topshiriqlar bor — kontentni almashtirish ularni buzadi. Baribir davom etish uchun --force.")
    tmp = tempfile.mkdtemp()
    try:
        snap = z.extract("content.db", tmp)
        chk = sqlite3.connect(snap)
        try:
            ok = chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and chk.execute("SELECT 1 FROM sqlite_master WHERE name='questions'").fetchone()
        finally:
            chk.close()
        if not ok:
            _fail("Paketdagi baza buzilgan.")
        if os.path.exists(cpath):
            bk = cpath + f".before-import-{utcnow()[:19].replace(':', '').replace('-', '')}.bak"
            src = sqlite3.connect(cpath); dst = sqlite3.connect(bk); src.backup(dst); src.close(); dst.close()
        for suf in ("-wal", "-shm"):
            if os.path.exists(cpath + suf):
                os.remove(cpath + suf)
        shutil.copyfile(snap, cpath)
        copied = 0
        for n in names:
            if n.startswith("media/") and not n.endswith("/"):
                dest = os.path.join(cfg.media_dir, n[len("media/"):])
                if not os.path.exists(dest):
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with z.open(n) as s, open(dest, "wb") as d:
                        shutil.copyfileobj(s, d)
                    copied += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    c2 = connect(cfg.db_path); init_db(c2); c2.close()   # eski paket bo'lsa ham schema yangilanadi
    return {"manifest": json.loads(z.read("manifest.json")), "media_copied": copied}
