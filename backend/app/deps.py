"""FastAPI bog'liqliklari: har so'rovga alohida DB ulanishi, joriy foydalanuvchi, rol tekshiruvi va CSRF."""
from fastapi import Depends, Request

from .config import Settings, get_settings
from .db import acquire, release
from .errors import ServiceError
from .security import same
from .services import auth

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
BLOCKED_OK = {"/api/v1/auth/me", "/api/v1/help"}   # bloklangan akkaunt faqat shularni ocha oladi (chiqish — POST /auth/logout)


def settings() -> Settings:
    return get_settings()


def get_conn(cfg: Settings = Depends(settings)):
    """Har so'rov ulanishni puldan oladi (bir vaqtda bitta so'rov): bitta ulanishni oqimlar o'rtasida bo'lishish tranzaksiyalarni aralashtirib yuborardi.
    SQLite (WAL + BEGIN IMMEDIATE + busy_timeout) yozuvlarni o'zi ketma-ketlashtiradi."""
    conn = acquire(cfg.db_path)
    try:
        yield conn
    finally:
        release(cfg.db_path, conn)


def _blocked_ok(request: Request, conn) -> bool:
    path = request.url.path
    if path == "/api/v1/auth/logout":
        return True
    if request.method != "GET":
        return False
    if path in BLOCKED_OK:
        return True
    if path.startswith("/api/v1/media/") and path[14:].isdigit():   # faqat Yordam sahifasidagi rasmlar
        return conn.execute("SELECT 1 FROM media_links WHERE owner_type='help' AND owner_id=1 AND media_id=?", (int(path[14:]),)).fetchone() is not None
    return False


def current_user(request: Request, conn=Depends(get_conn), cfg: Settings = Depends(settings)) -> dict:
    token = request.cookies.get(cfg.cookie_name)
    user = auth.validate_session(conn, cfg, token)
    if not user:
        raise ServiceError(401, "unauthenticated", "Tizimga qayta kiring.")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(cfg.csrf_header)
        if not sent or not same(sent, user["csrf_token"]):
            raise ServiceError(403, "csrf_failed", "Xavfsizlik tekshiruvi (CSRF) muvaffaqiyatsiz.")
    if user["status"] != "active" and not _blocked_ok(request, conn):
        raise ServiceError(403, "account_blocked", "Akkauntingiz bloklangan. Yordam sahifasi orqali bog'laning.")
    # Dasturchi Boshqaruvchi'ning barcha huquqlariga ega (qo'shimcha huquqlar developer_only orqali): servislar uchun "founder" sifatida ko'rinadi.
    user["real_role"] = user["role"]
    if user["role"] == "developer":
        user["role"] = "founder"
    return user


def require_role(*roles: str):
    """Backend har bir endpointda rolni tekshiradi (8.6-band)."""
    def dep(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise ServiceError(403, "forbidden", "Bu amal uchun ruxsat yo'q.")
        return user
    return dep


# Singleton bog'liqliklar: FastAPI bir so'rov ichida ularni bir marta hisoblaydi (kesh).
def developer_only(user: dict = Depends(current_user)) -> dict:
    if user["real_role"] != "developer":
        raise ServiceError(403, "forbidden", "Bu amal faqat Dasturchi uchun.")
    return user


founder_only = require_role("founder")
teacher_only = require_role("teacher")
student_only = require_role("student")
staff_only = require_role("founder", "teacher")
