"""Autentifikatsiya va 'bitta faol sessiya' qoidasi (v2.1, 2-bo'lim)."""
import sqlite3
from datetime import datetime, timedelta, timezone

from ..config import Settings
from ..db import tx, utcnow
from ..errors import ServiceError
from ..security import (DUMMY_HASH, hash_password, ip_digest, needs_rehash, new_token,
                        token_digest, verify_password)
from . import audit, usage


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _now_dt() -> datetime:
    return datetime.now(timezone.utc)


# Eng ko'p ishlatiladigan zaif parollar (barcha rollar uchun rad etiladi; solishtirish kichik harf, raqam/belgi bilan)
COMMON_PASSWORDS = frozenset("""
12345678 123456789 1234567890 12345678910 11111111 00000000 87654321 password password1 password123 passw0rd p@ssw0rd qwerty qwerty123
qwertyuiop qwerty12 asdfghjk asdfghjkl zxcvbnm 1q2w3e4r 1q2w3e4r5t 1qaz2wsx iloveyou admin123 admin1234 administrator welcome welcome1
letmein monkey dragon football baseball abc12345 abcd1234 123123123 123qweasd samsung uzbekistan toshkent tashkent barkamol barkamol123
parol123 parol1234 parolparol demo12345 founder123 developer123 changeme change-me
""".split())


def _check_password_policy(pw: str, cfg: Settings, role: str = "student") -> None:
    """Boshqaruvchi/Dasturchi parollari uzunroq (kamida 12); o'quvchi va ustoz uchun kamida cfg.min_password_len.
    Hamma rollar uchun: keng tarqalgan zaif parollar (12345678, qwerty…) va bitta belgidan iborat parollar rad etiladi."""
    need_len = max(cfg.min_password_len, 12) if role in ("founder", "developer") else cfg.min_password_len
    if len(pw or "") < need_len:
        raise ServiceError(422, "weak_password", f"Parol kamida {need_len} belgidan iborat bo'lishi kerak.")
    if role in ("founder", "developer") and (pw or "").isdigit():
        raise ServiceError(422, "weak_password", "Boshqaruvchi/Dasturchi paroli faqat raqamlardan iborat bo'lmasligi kerak.")
    low = (pw or "").lower()
    if low in COMMON_PASSWORDS or len(set(low)) < 3 or low.rstrip("0123456789") in COMMON_PASSWORDS and len(low) - len(low.rstrip("0123456789")) <= 3:
        raise ServiceError(422, "weak_password", "Bu parol juda oddiy va ko'p ishlatiladi. Boshqa, kuchliroq parol tanlang.")


def _locked(conn, username: str, iph: str | None, cfg: Settings) -> bool:
    """Brute-force himoyasi, uch qatlam (bitta yengil so'rov, indekslar bo'yicha):
    1) shu login + shu qurilma/IP: `max_failed_logins` marta xato -> bloklanadi;
    2) shu loginga HAMMA manbalardan jami 4x (taqsimlangan hujum) -> bloklanadi;
    3) bitta IP'dan turli loginlarga 20x (parol sepish, "password spraying") -> bloklanadi.
    Begona odam 1-qatlam tufayli boshqa foydalanuvchini (boshqa IP'dan) bloklab qo'ya olmaydi."""
    cutoff = _iso(_now_dt() - timedelta(minutes=cfg.lockout_window_min))
    pair, per_user, per_ip = conn.execute(
        "SELECT COALESCE(SUM(username=? AND ip_hash IS ?),0), COALESCE(SUM(username=?),0), COALESCE(SUM(ip_hash IS NOT NULL AND ip_hash=?),0) "
        "FROM login_attempts WHERE success=0 AND attempted_at>? AND (username=? OR ip_hash=?)",
        (username, iph, username, iph, cutoff, username, iph)).fetchone()
    m = cfg.max_failed_logins
    return pair >= m or per_user >= m * 4 or per_ip >= m * 20


def _may_login_blocked(status: str, role: str) -> bool:
    """Bloklangan o'quvchi/ustoz kira oladi, lekin faqat «bloklangan» ekrani va Yordam sahifasini ko'radi.
    Boshqaruvchi/Dasturchi bloklansa va o'chirilgan (archived) akkauntlar kira olmaydi."""
    return status == "blocked" and role in ("student", "teacher")


def login(conn: sqlite3.Connection, cfg: Settings, username: str, password: str,
          ip: str | None = None, user_agent: str | None = None) -> dict:
    username = (username or "").strip()
    iph = ip_digest(ip)

    if _locked(conn, username, iph, cfg):
        raise ServiceError(429, "too_many_attempts",
                           "Noto'g'ri urinishlar ko'p. Birozdan keyin qayta urinib ko'ring.")

    user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    ok = verify_password(password or "", user["password_hash"] if user else DUMMY_HASH)
    if not user or not ok:
        with tx(conn):
            conn.execute("INSERT INTO login_attempts(username, ip_hash, success, attempted_at) VALUES (?,?,0,?)",
                         (username, iph, utcnow()))
        raise ServiceError(401, "invalid_credentials", "Login yoki parol noto'g'ri.")
    if user["status"] != "active" and not _may_login_blocked(user["status"], user["role"]):
        raise ServiceError(403, "account_blocked", "Akkaunt bloklangan. Administrator bilan bog'laning.")

    token, csrf = new_token(), new_token()
    now = _now_dt()
    with tx(conn):
        # muddati o'tgan faol sessiyalarni yopamiz, shunda ular yangi loginga to'sqinlik qilmaydi
        stale_cutoff = _iso(now - timedelta(minutes=cfg.session_idle_min))
        conn.execute(
            "UPDATE user_sessions SET revoked_at=?, revoke_reason='expired' "
            "WHERE user_id=? AND revoked_at IS NULL AND (expires_at<=? OR last_seen_at<=?)",
            (_iso(now), user["id"], _iso(now), stale_cutoff),
        )
        # bitta akkaunt = bitta faol sessiya: yangi kirish eski sessiyani tugatadi va yangisiga o'tiladi
        conn.execute("UPDATE user_sessions SET revoked_at=?, revoke_reason='replaced' WHERE user_id=? AND revoked_at IS NULL",
                     (_iso(now), user["id"]))
        conn.execute(
            "INSERT INTO user_sessions(user_id, token_hash, csrf_token, created_at, last_seen_at,"
            " expires_at, ip_hash, user_agent) VALUES (?,?,?,?,?,?,?,?)",
            (user["id"], token_digest(token), csrf, _iso(now), _iso(now),
             _iso(now + timedelta(minutes=cfg.session_ttl_min)), iph, (user_agent or "")[:200]),
        )
        conn.execute("DELETE FROM login_attempts WHERE username=? AND success=0", (username,))
        if needs_rehash(user["password_hash"]):       # eski/og'ir hash -> joriy yengil Argon2id parametrlariga (parol endi qo'lda)
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(password), user["id"]))
        usage.record(conn, user["id"], now, login=True)
    return {"token": token, "csrf_token": csrf, "user": public_user(user)}


def public_user(row) -> dict:
    return {"id": row["id"], "username": row["username"], "role": row["role"],
            "status": row["status"], "must_change_password": bool(row["must_change_password"])}


def validate_session(conn: sqlite3.Connection, cfg: Settings, token: str | None) -> dict | None:
    """Har bir himoyalangan so'rovda chaqiriladi. Yaroqsiz bo'lsa None qaytaradi."""
    if not token:
        return None
    now = _now_dt()
    s = conn.execute(
        "SELECT s.*, u.username, u.role, u.status AS user_status, u.must_change_password "
        "FROM user_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?",
        (token_digest(token),),
    ).fetchone()
    if s and s["revoked_at"] is not None and s["revoke_reason"] == "replaced":
        raise ServiceError(401, "session_replaced", "Akkauntingizga boshqa qurilmadan kirildi, shuning uchun bu qurilmadagi sessiya tugatildi.")
    if not s or s["revoked_at"] is not None or (s["user_status"] != "active" and not _may_login_blocked(s["user_status"], s["role"])):
        return None
    idle_limit = _iso(now - timedelta(minutes=cfg.session_idle_min))
    if s["expires_at"] <= _iso(now) or s["last_seen_at"] <= idle_limit:
        with tx(conn):
            conn.execute("UPDATE user_sessions SET revoked_at=?, revoke_reason='expired' WHERE id=? AND revoked_at IS NULL",
                         (_iso(now), s["id"]))
        return None
    if s["last_seen_at"] <= _iso(now - timedelta(seconds=60)):   # yozuvlarni kamaytirish: daqiqada bir marta
        with tx(conn):
            conn.execute("UPDATE user_sessions SET last_seen_at=? WHERE id=?", (_iso(now), s["id"]))
            usage.record(conn, s["user_id"], now)
    return {"session_id": s["id"], "csrf_token": s["csrf_token"], "id": s["user_id"],
            "username": s["username"], "role": s["role"], "status": s["user_status"],
            "must_change_password": bool(s["must_change_password"])}


def logout(conn: sqlite3.Connection, session_id: int) -> None:
    with tx(conn):
        conn.execute("UPDATE user_sessions SET revoked_at=?, revoke_reason='logout' "
                     "WHERE id=? AND revoked_at IS NULL", (utcnow(), session_id))


def revoke_user_sessions(conn: sqlite3.Connection, user_id: int, reason: str) -> int:
    cur = conn.execute("UPDATE user_sessions SET revoked_at=?, revoke_reason=? "
                       "WHERE user_id=? AND revoked_at IS NULL", (utcnow(), reason, user_id))
    return cur.rowcount


def force_logout(conn: sqlite3.Connection, actor_id: int, user_id: int, actor_role: str = "developer") -> int:
    """Boshqaruvchi/Dasturchi majburiy logout — auditga yoziladi (SS-05)."""
    with tx(conn):
        t = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if not t:
            raise ServiceError(404, "not_found", "Foydalanuvchi topilmadi.")
        if actor_role != "developer" and t["role"] not in ("student", "teacher"):
            raise ServiceError(403, "forbidden", "Bu akkauntni faqat Dasturchi boshqara oladi.")
        n = revoke_user_sessions(conn, user_id, "forced_by_founder")
        audit.log(conn, actor_id, "session.force_logout", "user", user_id, after={"revoked": n})
    return n


def change_password(conn: sqlite3.Connection, cfg: Settings, user_id: int, current: str, new: str) -> None:
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user or not verify_password(current or "", user["password_hash"]):
        raise ServiceError(401, "invalid_credentials", "Joriy parol noto'g'ri.")
    _check_password_policy(new, cfg, user["role"])     # T-01: rolga mos uzunlik (Boshqaruvchi/Dasturchi uchun 12)
    if verify_password(new or "", user["password_hash"]):
        raise ServiceError(422, "weak_password", "Yangi parol joriy paroldan farq qilishi kerak.")
    with tx(conn):
        conn.execute("UPDATE users SET password_hash=?, must_change_password=0, updated_at=? WHERE id=?",
                     (hash_password(new), utcnow(), user_id))
        audit.log(conn, user_id, "user.password_changed", "user", user_id)


def reset_password(conn: sqlite3.Connection, cfg: Settings, actor_id: int, user_id: int, new: str,
                   actor_role: str = "developer") -> None:
    """Parolni Boshqaruvchi (ustoz/o'quvchi uchun) yoki Dasturchi (hamma uchun) tayinlaydi. Foydalanuvchi parolni almashtirishga
    majbur qilinmaydi; eski sessiyalar bekor qilinadi."""
    with tx(conn):
        t = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if not t:
            raise ServiceError(404, "not_found", "Foydalanuvchi topilmadi.")
        if actor_role != "developer" and t["role"] not in ("student", "teacher"):
            raise ServiceError(403, "forbidden", "Bu akkaunt parolini faqat Dasturchi o'zgartira oladi.")
        _check_password_policy(new, cfg, t["role"])
        conn.execute("UPDATE users SET password_hash=?, must_change_password=0, updated_at=? WHERE id=?",
                     (hash_password(new), utcnow(), user_id))
        revoke_user_sessions(conn, user_id, "password_reset")
        audit.log(conn, actor_id, "user.password_reset", "user", user_id)
