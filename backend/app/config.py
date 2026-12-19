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
DEFAULT_DB = os.path.join(DATA_DIR, "db", "barkamol.db")
DEFAULT_MEDIA = os.path.join(DATA_DIR, "media")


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
    docs_enabled: bool = os.environ.get("BAM_DOCS", "1") == "1"   # productionda BAM_DOCS=0
    cookie_name: str = "bam_session"
    csrf_header: str = "X-CSRF-Token"
    frontend_dir: str = os.environ.get("BAM_FRONTEND_DIR", "../frontend")


def get_settings() -> Settings:
    return Settings()


def ensure_data_layout() -> None:
    """data/db, data/media papkalarini yaratadi. Eski joylashuvdan (backend/data/barkamol.db, backend/data/media) bazani
    va fayllarni BIR MARTA, faqat yangi joyda baza hali yo'q bo'lsa ko'chiradi (hech narsa o'chirilmaydi, faqat ko'chiriladi)."""
    import shutil
    os.makedirs(os.path.dirname(DEFAULT_DB), exist_ok=True)
    os.makedirs(DEFAULT_MEDIA, exist_ok=True)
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
