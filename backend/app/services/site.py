"""Yordam sahifasi (faqat Dasturchi tahrirlaydi), popup xabarlar, versiyalar tarixi."""
import json
import re

from .. import APP_NAME, APP_VERSION
from ..db import tx, utcnow
from . import audit, blocks as blocks_svc
from . import media as media_svc
from .common import check_date, need, today

ROLES = ("student", "teacher", "founder")
ROLE_LABELS = {"student": "O'quvchilar", "teacher": "Ustozlar", "founder": "Boshqaruvchi"}


# ---------- versiyalar
def record_version(conn, version: str) -> None:
    """Ilova ishga tushganda joriy versiyani yozadi (yangilanish tarixi uchun)."""
    with tx(conn):
        conn.execute("INSERT OR IGNORE INTO version_history(version, applied_at) VALUES (?,?)", (version, utcnow()))


# ---------- yordam
def _telegram(value) -> str:
    v = (value or "").strip() if isinstance(value, str) else ""
    if not v:
        return ""
    v = re.sub(r"^(https?://)?(t\.me/|telegram\.me/)", "", v, flags=re.I).lstrip("@").strip("/")
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", v), 422, "validation",
         "Telegram nomi noto'g'ri. Masalan: @admin_nomi yoki https://t.me/admin_nomi")
    return v


def help_get(conn) -> dict:
    r = conn.execute("SELECT * FROM help_page WHERE id=1").fetchone()
    d = dict(r) if r else {"telegram": "", "about": "", "blocks": None, "updated_at": None}
    hist = [dict(x) for x in conn.execute("SELECT version, applied_at FROM version_history ORDER BY applied_at DESC LIMIT 15")]
    return {
        "telegram": d["telegram"], "telegram_url": f"https://t.me/{d['telegram']}" if d["telegram"] else "",
        "about": d["about"], "blocks": blocks_svc.present(conn, d["blocks"]), "updated_at": d["updated_at"],
        "app_name": APP_NAME, "version": APP_VERSION, "history": hist,
    }


def help_put(conn, actor_id: int, telegram, about, blocks) -> dict:
    tg = _telegram(telegram)
    about = (about or "").strip() if isinstance(about, str) else ""
    need(len(about) <= 4000, 422, "validation", "«Platforma haqida» matni juda uzun (4000 belgigacha).")
    raw, _plain, ids = blocks_svc.prepare(conn, blocks if blocks is not None else [])
    with tx(conn):
        conn.execute("INSERT INTO help_page(id,telegram,about,blocks,updated_at,updated_by) VALUES (1,?,?,?,?,?) "
                     "ON CONFLICT(id) DO UPDATE SET telegram=excluded.telegram, about=excluded.about, blocks=excluded.blocks, "
                     "updated_at=excluded.updated_at, updated_by=excluded.updated_by", (tg, about, raw, utcnow(), actor_id))
        media_svc.set_links(conn, "help", 1, ids)
        audit.log(conn, actor_id, "help.update", "help", 1, after={"telegram": tg})
    return help_get(conn)


# ---------- popup
def _clean(data: dict) -> dict:
    title = (data.get("title") or "").strip() if isinstance(data.get("title"), str) else ""
    need(1 <= len(title) <= 120, 422, "validation", "Sarlavha 1–120 belgi bo'lishi kerak.")
    body = (data.get("body") or "").strip() if isinstance(data.get("body"), str) else ""
    need(len(body) <= 2000, 422, "validation", "Matn 2000 belgidan oshmasligi kerak.")
    roles = data.get("roles")
    need(isinstance(roles, list) and roles and all(r in ROLES for r in roles), 422, "validation", "Kimlarga ko'rsatilishini tanlang.")
    need(data.get("frequency") in ("once", "always"), 422, "validation", "Ko'rsatish usulini tanlang.")
    url = (data.get("link_url") or "").strip() if isinstance(data.get("link_url"), str) else ""
    label = (data.get("link_label") or "").strip() if isinstance(data.get("link_label"), str) else ""
    if url:
        need(re.fullmatch(r"https?://[^\s<>\"']{3,500}", url), 422, "validation", "Havola https:// bilan boshlanishi kerak.")
        need(1 <= len(label) <= 40, 422, "validation", "Tugma yozuvini kiriting (40 belgigacha).")
    else:
        label = ""
    a = check_date(data["starts_on"], "Boshlanish sanasi") if data.get("starts_on") else None
    b = check_date(data["ends_on"], "Tugash sanasi") if data.get("ends_on") else None
    need(not (a and b and b < a), 422, "validation", "Tugash sanasi boshlanishdan oldin bo'lishi mumkin emas.")
    mid = data.get("media_id")
    return {"title": title, "body": body, "roles": ",".join(r for r in ROLES if r in roles), "frequency": data["frequency"],
            "link_url": url or None, "link_label": label or None, "starts_on": a, "ends_on": b, "media_id": mid or None,
            "is_active": 1 if data.get("is_active", True) else 0}


def _row(conn, r) -> dict:
    d = dict(r)
    d["roles"] = d["roles"].split(",")
    d["media"] = (media_svc.refs(conn, [d["media_id"]]) or [None])[0] if d.get("media_id") else None
    d["is_active"] = bool(d["is_active"])
    return d


def _check_media(conn, mid):
    if mid:
        need(isinstance(mid, int) and not isinstance(mid, bool) and
             conn.execute("SELECT 1 FROM media_assets WHERE id=?", (mid,)).fetchone(), 422, "validation", "Rasm topilmadi.")
        need(media_svc.get(conn, mid)["kind"] in ("image", "gif"), 422, "validation", "Popup uchun faqat rasm yoki GIF mumkin.")


def popup_list(conn) -> list[dict]:
    rows = conn.execute("SELECT p.*, (SELECT COUNT(*) FROM popup_seen s WHERE s.popup_id=p.id) AS seen_count "
                        "FROM popups p ORDER BY p.id DESC").fetchall()
    return [_row(conn, r) for r in rows]


def popup_save(conn, actor_id: int, data: dict, popup_id: int | None = None) -> dict:
    c = _clean(data)
    _check_media(conn, c["media_id"])
    now = utcnow()
    with tx(conn):
        if popup_id is None:
            cur = conn.execute("INSERT INTO popups(title,body,media_id,link_label,link_url,roles,frequency,is_active,starts_on,ends_on,"
                               "created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                               (c["title"], c["body"], c["media_id"], c["link_label"], c["link_url"], c["roles"], c["frequency"],
                                c["is_active"], c["starts_on"], c["ends_on"], actor_id, now, now))
            popup_id = cur.lastrowid
            act = "popup.create"
        else:
            need(conn.execute("SELECT 1 FROM popups WHERE id=?", (popup_id,)).fetchone(), 404, "not_found", "Popup topilmadi.")
            conn.execute("UPDATE popups SET title=?,body=?,media_id=?,link_label=?,link_url=?,roles=?,frequency=?,is_active=?,"
                         "starts_on=?,ends_on=?,updated_at=? WHERE id=?",
                         (c["title"], c["body"], c["media_id"], c["link_label"], c["link_url"], c["roles"], c["frequency"],
                          c["is_active"], c["starts_on"], c["ends_on"], now, popup_id))
            act = "popup.update"
        media_svc.set_links(conn, "popup", popup_id, [c["media_id"]] if c["media_id"] else [])
        audit.log(conn, actor_id, act, "popup", popup_id, after={"title": c["title"], "roles": c["roles"], "frequency": c["frequency"]})
    return _row(conn, conn.execute("SELECT *, 0 AS seen_count FROM popups WHERE id=?", (popup_id,)).fetchone())


def popup_delete(conn, actor_id: int, popup_id: int) -> None:
    with tx(conn):
        r = conn.execute("SELECT title FROM popups WHERE id=?", (popup_id,)).fetchone()
        need(r, 404, "not_found", "Popup topilmadi.")
        conn.execute("DELETE FROM popup_seen WHERE popup_id=?", (popup_id,))
        conn.execute("DELETE FROM popups WHERE id=?", (popup_id,))
        media_svc.set_links(conn, "popup", popup_id, [])
        audit.log(conn, actor_id, "popup.delete", "popup", popup_id, before={"title": r["title"]})


def popup_reset_seen(conn, actor_id: int, popup_id: int) -> None:
    """«Bir marta» popupni hamma uchun yana ko'rsatiladigan qiladi."""
    with tx(conn):
        need(conn.execute("SELECT 1 FROM popups WHERE id=?", (popup_id,)).fetchone(), 404, "not_found", "Popup topilmadi.")
        conn.execute("DELETE FROM popup_seen WHERE popup_id=?", (popup_id,))
        audit.log(conn, actor_id, "popup.reset", "popup", popup_id)


def popups_pending(conn, user: dict) -> list[dict]:
    t = today()
    role = user["role"]          # developer -> founder
    out = []
    for r in conn.execute("SELECT * FROM popups WHERE is_active=1 AND (starts_on IS NULL OR starts_on<=?) AND (ends_on IS NULL OR ends_on>=?) "
                          "ORDER BY id", (t, t)):
        if role not in r["roles"].split(","):
            continue
        if r["frequency"] == "once" and conn.execute("SELECT 1 FROM popup_seen WHERE popup_id=? AND user_id=?", (r["id"], user["id"])).fetchone():
            continue
        d = _row(conn, r)
        out.append({k: d[k] for k in ("id", "title", "body", "media", "link_label", "link_url", "frequency")})
    return out


def popup_seen(conn, user_id: int, popup_id: int) -> None:
    with tx(conn):
        if conn.execute("SELECT 1 FROM popups WHERE id=?", (popup_id,)).fetchone():
            conn.execute("INSERT OR IGNORE INTO popup_seen(popup_id,user_id,seen_at) VALUES (?,?,?)", (popup_id, user_id, utcnow()))
