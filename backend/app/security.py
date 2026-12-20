"""Parol hashing va token yordamchilari.

Argon2id (argon2-cffi) mavjud bo'lsa shu ishlatiladi (spetsifikatsiya 11.1).
Mavjud bo'lmasa — standart kutubxonadagi scrypt (xotira-og'ir KDF) zaxira sifatida.
Ikkala format ham verify_password orqali tekshiriladi.
"""
import base64
import hashlib
import hmac
import secrets

import threading

try:  # pragma: no cover - muhitga bog'liq
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError

    # OWASP tavsiyasi (m=19 MiB, t=2, p=1): standart 64 MiB x 4 oqimdan ~4 baravar yengil, arzon serverda bir vaqtdagi
    # kirishlar xotirani to'ldirib yubora olmaydi, xavfsizlik darajasi esa deyarli o'zgarmaydi.
    _ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
except ImportError:  # pragma: no cover
    _ph = None

# Bir vaqtda ko'pi bilan 3 ta parol hisoblash: login oqimi (DoS) xotira va CPU'ni to'ldirib yubora olmaydi.
_KDF_GATE = threading.BoundedSemaphore(3)

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    with _KDF_GATE:
        if _ph is not None:
            return _ph.hash(password)
        salt = secrets.token_bytes(16)
        dk = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
        return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def needs_rehash(stored: str) -> bool:
    """Eski (og'irroq yoki boshqa parametrli) hash bo'lsa — keyingi muvaffaqiyatli kirishda yangilanadi."""
    try:
        return _ph is not None and (not stored.startswith("$argon2") or _ph.check_needs_rehash(stored))
    except Exception:  # pragma: no cover
        return False


def verify_password(password: str, stored: str) -> bool:
    with _KDF_GATE:
        return _verify(password, stored)


def _verify(password: str, stored: str) -> bool:
    if stored.startswith("$argon2"):
        if _ph is None:
            return False
        try:
            return _ph.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    if stored.startswith("scrypt$"):
        try:
            _, n, r, p, salt, dk = stored.split("$")
            calc = hashlib.scrypt(
                password.encode(), salt=base64.b64decode(salt),
                n=int(n), r=int(r), p=int(p), dklen=32,
            )
            return hmac.compare_digest(calc, base64.b64decode(dk))
        except (ValueError, TypeError):
            return False
    return False


# Mavjud bo'lmagan foydalanuvchi uchun ham vaqtni tenglashtirish (username enumeration oldini olish)
DUMMY_HASH = hash_password("dummy-password-for-timing")


def same(a: str, b: str) -> bool:
    """Doimiy vaqtda taqqoslash (CSRF/token)."""
    return hmac.compare_digest((a or "").encode(), (b or "").encode())


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """Sessiya tokeni bazada faqat hash ko'rinishida saqlanadi."""
    return hashlib.sha256(token.encode()).hexdigest()


def ip_digest(ip: str | None) -> str | None:
    return hashlib.sha256(ip.encode()).hexdigest()[:32] if ip else None
