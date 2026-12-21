"""Telegram bot: bog'lash, eslatmalar, Dasturchiga ogohlantirish. Token bo'lmasa hamma funksiya jim o'chiq (xato bermaydi).

Xavfsizlik: bot faqat serverdan tashqariga (api.telegram.org) so'rov yuboradi va uzoq so'rov (getUpdates) bilan xabar oladi — serverga
kiruvchi port/webhook ochilmaydi. Foydalanuvchi o'z akkauntini bir martalik kod bilan bog'laydi (/start KOD); kod 15 daqiqa amal qiladi.
"""
import json
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from ..db import tx, utcnow
from .common import need

_ALERT_SEEN: dict[str, float] = {}
_API = "https://api.telegram.org/bot{token}/{method}"


def enabled(cfg) -> bool:
    return bool(cfg.telegram_token)


def api(cfg, method: str, payload: dict | None = None, timeout: int = 15) -> dict | None:
    if not enabled(cfg):
        return None
    req = urllib.request.Request(_API.format(token=cfg.telegram_token, method=method), data=json.dumps(payload or {}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def send_message(cfg, chat_id: str, text: str) -> bool:
    r = api(cfg, "sendMessage", {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True})
    return bool(r and r.get("ok"))


def chat_of(conn, user_id: int) -> str | None:
    r = conn.execute("SELECT chat_id FROM telegram_links WHERE user_id=?", (user_id,)).fetchone()
    return r[0] if r else None


def send_to_user(conn, cfg, user_id: int, text: str, reminder: bool = False) -> bool:
    r = conn.execute("SELECT chat_id,reminders FROM telegram_links WHERE user_id=?", (user_id,)).fetchone()
    if not r or (reminder and not r["reminders"]):
        return False
    return send_message(cfg, r["chat_id"], text)


def alert_developers(conn, cfg, text: str, key: str | None = None, every_hours: float = 6) -> int:
    """Faol Dasturchilarga ogohlantirish; bir xil `key` har `every_hours` soatda bir martadan ko'p yuborilmaydi."""
    if not enabled(cfg):
        return 0
    k = key or text[:80]
    now = time.monotonic()
    if now - _ALERT_SEEN.get(k, -1e9) < every_hours * 3600:
        return 0
    _ALERT_SEEN[k] = now
    n = 0
    for r in conn.execute("SELECT t.chat_id FROM telegram_links t JOIN users u ON u.id=t.user_id WHERE u.role='developer' AND u.status='active'"):
        n += send_message(cfg, r[0], "⚠️ Barkamol: " + text)
    return n


# ---------------------------------------------------------------- bog'lash
def status(conn, cfg, user_id: int) -> dict:
    r = conn.execute("SELECT reminders,linked_at FROM telegram_links WHERE user_id=?", (user_id,)).fetchone()
    return {"enabled": enabled(cfg), "bot": cfg.telegram_bot_username or None, "linked": bool(r),
            "reminders": bool(r["reminders"]) if r else None, "linked_at": r["linked_at"] if r else None}


def create_link_code(conn, cfg, user_id: int) -> dict:
    need(enabled(cfg), 409, "telegram_off", "Telegram bot sozlanmagan (BAM_TELEGRAM_TOKEN).")
    code = secrets.token_hex(3).upper()
    exp = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    with tx(conn):
        conn.execute("DELETE FROM telegram_link_codes WHERE user_id=? OR expires_at<?", (user_id, utcnow()))
        conn.execute("INSERT INTO telegram_link_codes(code,user_id,expires_at) VALUES (?,?,?)", (code, user_id, exp))
    return {"code": code, "expires_minutes": 15, "bot": cfg.telegram_bot_username or None,
            "link": f"https://t.me/{cfg.telegram_bot_username}?start={code}" if cfg.telegram_bot_username else None}


def unlink(conn, user_id: int) -> dict:
    with tx(conn):
        conn.execute("DELETE FROM telegram_links WHERE user_id=?", (user_id,))
    return {"linked": False}


def set_reminders(conn, user_id: int, on: bool) -> dict:
    with tx(conn):
        conn.execute("UPDATE telegram_links SET reminders=? WHERE user_id=?", (int(bool(on)), user_id))
    return {"reminders": bool(on)}


def handle_update(conn, cfg, upd: dict) -> None:
    """Botga kelgan xabar: /start KOD (bog'lash), /stop (uzish), /id, /help."""
    msg = upd.get("message") or {}
    chat = str((msg.get("chat") or {}).get("id") or "")
    text = (msg.get("text") or "").strip()
    if not chat or not text or (msg.get("chat") or {}).get("type") != "private":
        return
    parts = text.split()
    cmd = parts[0].split("@")[0].lower()
    if cmd == "/start" and len(parts) > 1:
        code = parts[1].strip().upper()
        row = conn.execute("SELECT user_id,expires_at FROM telegram_link_codes WHERE code=?", (code,)).fetchone()
        if not row or row["expires_at"] < utcnow():
            return void(send_message(cfg, chat, "Kod noto'g'ri yoki muddati o'tgan. Ilovada yangi kod oling (Profil → Telegram)."))
        with tx(conn):
            conn.execute("DELETE FROM telegram_links WHERE chat_id=? OR user_id=?", (chat, row["user_id"]))
            conn.execute("INSERT INTO telegram_links(user_id,chat_id,linked_at) VALUES (?,?,?)", (row["user_id"], chat, utcnow()))
            conn.execute("DELETE FROM telegram_link_codes WHERE code=?", (code,))
        send_message(cfg, chat, "✅ Akkauntingiz ulandi. Dars, to'lov va maqsad eslatmalari shu yerga keladi. Uzish: /stop")
    elif cmd == "/stop":
        with tx(conn):
            conn.execute("DELETE FROM telegram_links WHERE chat_id=?", (chat,))
        send_message(cfg, chat, "Uzildi. Qayta ulash uchun ilovadan yangi kod oling.")
    elif cmd == "/id":
        send_message(cfg, chat, f"Chat ID: {chat}")
    else:
        send_message(cfg, chat, "Barkamol Avto Maktab boti. Ulash: ilovada Profil → Telegram → kodni oling, so'ng /start KOD yuboring.")


def void(_):
    return None


def poll_once(conn, cfg, offset: int | None, timeout: int = 20) -> int | None:
    """getUpdates (uzoq so'rov). Keyingi offset qaytaradi."""
    r = api(cfg, "getUpdates", {"offset": offset, "timeout": timeout, "allowed_updates": ["message"]}, timeout=timeout + 10)
    if not r or not r.get("ok"):
        return offset
    for u in r.get("result", []):
        offset = u["update_id"] + 1
        try:
            handle_update(conn, cfg, u)
        except Exception:
            pass
    return offset


def send_document(cfg, chat_id: str, path: str, caption: str = "") -> bool:
    """Fayl yuborish (zaxira uchun asosan deploy/backup.sh curl bilan yuboradi; bu — Python orqali kerak bo'lganda)."""
    import mimetypes, os, uuid
    if not enabled(cfg):
        return False
    b = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n--{b}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption}\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{os.path.basename(path)}\"\r\nContent-Type: {mimetypes.guess_type(path)[0] or 'application/octet-stream'}\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(_API.format(token=cfg.telegram_token, method="sendDocument"), data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return bool(json.loads(r.read().decode()).get("ok"))
    except Exception:
        return False
