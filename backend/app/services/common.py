import unicodedata
from datetime import date, datetime, timedelta, timezone

from ..errors import ServiceError

# O'zbekiston: UTC+5, yozgi/qishki vaqt yo'q
TZ = timezone(timedelta(hours=5))

_APOS = dict.fromkeys(map(ord, "‘’ʻʼ`´"), "'")


def today() -> str:
    return datetime.now(TZ).date().isoformat()


def check_date(value, label: str) -> str:
    """YYYY-MM-DD formatidagi haqiqiy sana."""
    try:
        return date.fromisoformat((value or "").strip()).isoformat()
    except ValueError:
        raise ServiceError(422, "validation",
                           f"{label} YYYY-OO-KK ko'rinishida kiritilishi kerak (masalan 2005-03-21).")


def parse_dt(value, label: str) -> str:
    """ISO sana-vaqt -> UTC 'YYYY-MM-DDTHH:MM:SS.ffffffZ'. Zonasiz qiymat O'zbekiston vaqti (UTC+5) deb olinadi."""
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        raise ServiceError(422, "validation", f"{label} noto'g'ri formatda (masalan 2026-12-01T09:00).")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def from_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def page(limit, offset) -> tuple[int, int]:
    """Default 20, maksimal 50 (spetsifikatsiya 8.6)."""
    return max(1, min(int(limit or 20), 50)), max(0, int(offset or 0))


def normalize_uz(text: str) -> str:
    """Qidiruv uchun: NFC + barcha apostrof variantlari (U+2018/2019/02BB/02BC...) -> ' + kichik harf (9.6)."""
    return unicodedata.normalize("NFC", text or "").translate(_APOS).casefold().strip()


def like_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def need(cond, status: int, code: str, message: str) -> None:
    if not cond:
        raise ServiceError(status, code, message)
