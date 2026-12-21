import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# Loyiha ildizi (backend/ va frontend/ yonidagi papka). BARCHA o'zgaruvchan ma'lumot (baza, yuklangan fayllar, zaxira)
# shu yerdagi `data/` papkasida turadi: kod yangilanganda tegilmaydi, zaxira va boshqa serverga ko'chirish bitta papka bilan bajariladi.
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.abspath(os.environ.get("BAM_DATA_DIR") or os.path.join(ROOT_DIR, "data"))
# Ikki alohida baza (har biri o'z papkasida):
#   data/accounts/accounts.db — akkauntlar, o'quvchilar, guruhlar, moliya, urinishlar, foydalanish tarixi (shaxsiy ma'lumotlar)
#   data/content/content.db   — savollar, testlar, biletlar, darslar, materiallar, yo'l belgilari, media ro'yxati (maktabga topshiriladigan kontent)
DEFAULT_DB = os.path.join(DATA_DIR, "accounts", "accounts.db")
DEFAULT_CONTENT_DB = os.path.join(DATA_DIR, "content", "content.db")
LEGACY_DB = os.path.join(DATA_DIR, "db", "barkamol.db")   # 2.8.x gacha bitta baza
DEFAULT_MEDIA = os.path.join(DATA_DIR, "media")


def content_path_for(db_path: str) -> str:
    """Akkaunt bazasi yo'liga mos kontent bazasi yo'li. Standart joylashuvda data/content/content.db; BAM_CONTENT_DB_PATH bilan
    o'zgartiriladi; boshqa yo'l (masalan, testlarda) uchun yoniga `<nom>.content.db` qo'yiladi."""
    if db_path == ":memory:":
        return ":memory:"
    env = os.environ.get("BAM_CONTENT_DB_PATH")
    ap = os.path.abspath(db_path)
    if env and ap == os.path.abspath(os.environ.get("BAM_DB_PATH") or DEFAULT_DB):
        return os.path.abspath(env)
    if ap == DEFAULT_DB:
        return DEFAULT_CONTENT_DB
    base, ext = os.path.splitext(ap)
    return f"{base}.content{ext or '.db'}"


@dataclass(frozen=True)
class Settings:
    data_dir: str = DATA_DIR
    db_path: str = os.environ.get("BAM_DB_PATH") or DEFAULT_DB
    media_dir: str = os.environ.get("BAM_MEDIA_DIR") or DEFAULT_MEDIA
    session_ttl_min: int = _int("BAM_SESSION_TTL_MIN", 720)
    session_idle_min: int = _int("BAM_SESSION_IDLE_MIN", 120)
    cookie_secure: bool = os.environ.get("BAM_COOKIE_SECURE", "0") == "1"
    max_failed_logins: int = _int("BAM_MAX_FAILED_LOGINS", 5)
    lockout_window_min: int = _int("BAM_LOCKOUT_WINDOW_MIN", 15)
    min_password_len: int = _int("BAM_MIN_PASSWORD_LEN", 8)
    docs_enabled: bool = os.environ.get("BAM_DOCS", "0") == "1"   # xavfsiz standart: API hujjatlari o'chiq (ishlab chiqishda BAM_DOCS=1)
    # Yengil himoya (RAMda, so'rov boshiga ~1 mks): bir IP uchun daqiqada so'rovlar soni
    rate_api: int = _int("BAM_RATE_API", 600)          # umumiy /api (jonli so'rovlar — battle, bildirishnoma — hisobga olingan)
    rate_write: int = _int("BAM_RATE_WRITE", 240)      # POST/PUT/PATCH/DELETE
    rate_login: int = _int("BAM_RATE_LOGIN", 20)       # /auth/login
    rate_upload: int = _int("BAM_RATE_UPLOAD", 30)     # /media yuklash
    max_json_bytes: int = _int("BAM_MAX_JSON_BYTES", 1_048_576)   # JSON so'rov tanasi (1 MB); fayl yuklash alohida limit bilan
    telegram_token: str = os.environ.get("BAM_TELEGRAM_TOKEN", "")          # BotFather tokeni (bo'sh bo'lsa Telegram o'chiq)
    telegram_bot_username: str = os.environ.get("BAM_TELEGRAM_BOT", "")      # masalan: BarkamolBot (havola uchun)
    cookie_name: str = "bam_session"
    csrf_header: str = "X-CSRF-Token"
    frontend_dir: str = os.environ.get("BAM_FRONTEND_DIR", "../frontend")

    @property
    def content_db_path(self) -> str:
        return content_path_for(self.db_path)


def get_settings() -> Settings:
    return Settings()


def ensure_data_layout() -> None:
    """data/db, data/media papkalarini yaratadi. Eski joylashuvdan (backend/data/barkamol.db, backend/data/media) bazani
    va fayllarni BIR MARTA, faqat yangi joyda baza hali yo'q bo'lsa ko'chiradi (hech narsa o'chirilmaydi, faqat ko'chiriladi)."""
    import shutil
    os.makedirs(os.path.dirname(DEFAULT_DB), exist_ok=True)
    os.makedirs(os.path.dirname(DEFAULT_CONTENT_DB), exist_ok=True)
    os.makedirs(DEFAULT_MEDIA, exist_ok=True)
    # 2.8.x: data/db/barkamol.db -> data/accounts/accounts.db (kontent keyin init_db da content.db ga ajratiladi)
    if os.path.isfile(LEGACY_DB) and not os.path.exists(DEFAULT_DB):
        for suf in ("", "-wal", "-shm"):
            if os.path.exists(LEGACY_DB + suf):
                shutil.move(LEGACY_DB + suf, DEFAULT_DB + suf)
    legacy = os.path.join(ROOT_DIR, "backend", "data")
    old_db = os.path.join(legacy, "barkamol.db")
    if os.path.isfile(old_db) and not os.path.exists(DEFAULT_DB):
        for suf in ("", "-wal", "-shm"):
            if os.path.exists(old_db + suf):
                shutil.move(old_db + suf, DEFAULT_DB + suf)
        old_media = os.path.join(legacy, "media")
        if os.path.isdir(old_media):
            for name in os.listdir(old_media):
                dst = os.path.join(DEFAULT_MEDIA, name)
                if not os.path.exists(dst):
                    shutil.move(os.path.join(old_media, name), dst)
