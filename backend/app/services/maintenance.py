"""Texnik xizmat: ishlatilmagan media'ni tozalash va ishga tushirishdan oldingi tekshiruv (preflight)."""
import json
import os
from datetime import timedelta

from ..db import utcnow
from .common import from_iso


def _referenced_media_ids(conn) -> set[int]:
    ids = {r[0] for r in conn.execute("SELECT media_id FROM media_links")}
    ids |= {r[0] for r in conn.execute("SELECT avatar_media_id FROM users WHERE avatar_media_id IS NOT NULL")}
    ids |= {r[0] for r in conn.execute("SELECT media_id FROM road_signs WHERE media_id IS NOT NULL")}
    for (c,) in conn.execute("SELECT content FROM questions"):
        m = json.loads(c).get("media")
        if isinstance(m, dict) and m.get("id"):
            ids.add(m["id"])
    for (c,) in conn.execute("SELECT content FROM attempt_questions"):      # muzlatilgan urinishlar ham fayl talab qiladi
        m = json.loads(c).get("media")
        if isinstance(m, dict) and m.get("id"):
            ids.add(m["id"])
    for (j,) in conn.execute("SELECT media_ids FROM notifications WHERE media_ids IS NOT NULL"):
        ids |= set(json.loads(j))
    return ids


def prune_security(conn, now_iso: str | None = None) -> dict:
    """Xavfsizlik jadvallari cheksiz o'smasligi uchun (login urinishlari 1 kun, tugagan sessiyalar 7 kun saqlanadi)."""
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    f = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    a = conn.execute("DELETE FROM login_attempts WHERE attempted_at<?", (f(now - timedelta(days=1)),)).rowcount
    b = conn.execute("DELETE FROM user_sessions WHERE revoked_at IS NOT NULL AND revoked_at<?", (f(now - timedelta(days=7)),)).rowcount
    return {"login_attempts": a, "sessions": b}


def media_gc(conn, media_dir: str, apply: bool = False, min_age_hours: int = 24) -> dict:
    """Hech qayerda ishlatilmagan (yuklangan, lekin biriktirilmagan) fayllarni topadi; apply=True bo'lsa o'chiradi."""
    used = _referenced_media_ids(conn)
    limit = from_iso(utcnow()) - timedelta(hours=min_age_hours)
    orphans = [r for r in conn.execute("SELECT id,path,size_bytes,created_at FROM media_assets") if r["id"] not in used and from_iso(r["created_at"]) < limit]
    freed = 0
    if apply:
        for r in orphans:
            conn.execute("DELETE FROM media_assets WHERE id=?", (r["id"],))
            if not conn.execute("SELECT 1 FROM media_assets WHERE path=?", (r["path"],)).fetchone():   # bir xil fayl boshqa yozuvda ishlatilmasa
                full = os.path.join(media_dir, r["path"])
                if os.path.isfile(full):
                    os.remove(full)
            freed += r["size_bytes"]
    return {"orphans": len(orphans), "freed_bytes": freed if apply else sum(r["size_bytes"] for r in orphans), "applied": apply}


def preflight(conn, cfg) -> list[tuple[str, str, str]]:
    """[(daraja, tekshiruv, izoh)] — daraja: OK | OGOHLANTIRISH | XATO."""
    out = []
    add = lambda lvl, name, note="": out.append((lvl, name, note))
    q = lambda sql: conn.execute(sql).fetchone()[0]
    add("OK" if q("SELECT COUNT(*) FROM users WHERE role='developer' AND status='active'") else "XATO", "Faol Dasturchi akkaunti")
    add("OK" if q("SELECT COUNT(*) FROM users WHERE role='founder' AND status='active'") else "OGOHLANTIRISH", "Faol Boshqaruvchi akkaunti (Dasturchi panelidan yaratiladi)")
    n = q("SELECT COUNT(*) FROM questions WHERE status='published'")
    add("OK" if n >= 200 else "OGOHLANTIRISH", f"Nashr qilingan savollar: {n}", "" if n >= 200 else "Haqiqiy imtihon uchun rasmiy bazani import qiling (demo savollar rasmiy emas).")
    demo = q("SELECT COUNT(*) FROM users WHERE username IN ('ustoz1','ustoz2','ali','vali','sami')")
    add("OGOHLANTIRISH" if demo else "OK", "Demo akkauntlar", "Productionda demo akkauntlarni o'chiring/bloklang." if demo else "")
    prof = q("SELECT COUNT(*) FROM exam_profiles WHERE status='published'")
    add("OK" if prof else "OGOHLANTIRISH", f"Nashr qilingan imtihon profillari: {prof}", "" if prof else "Profil qiymatlarini rasmiy manba bilan tekshirib nashr qiling.")
    nodes = q("SELECT COUNT(*) FROM questions WHERE status='published' AND (review_required=1)")
    add("OGOHLANTIRISH" if nodes else "OK", f"Qayta ko'rib chiqilishi kerak savollar: {nodes}")
    add("OK" if cfg.cookie_secure else "OGOHLANTIRISH", "HTTPS cookie (BAM_COOKIE_SECURE=1)", "" if cfg.cookie_secure else "Productionda yoqing.")
    add("OK" if not cfg.docs_enabled else "OGOHLANTIRISH", "API hujjati yashirilgan (BAM_DOCS=0)", "" if not cfg.docs_enabled else "Productionda o'chiring.")
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    add("OK" if not fk else "XATO", "Bazadagi bog'lanishlar butunligi", f"{len(fk)} ta buzilish" if fk else "")
    mdir_ok = os.path.isdir(cfg.media_dir) or not q("SELECT COUNT(*) FROM media_assets")
    add("OK" if mdir_ok else "XATO", "Media papkasi mavjud")
    return out
