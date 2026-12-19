"""Parol hashing va token yordamchilari.

Argon2id (argon2-cffi) mavjud bo'lsa shu ishlatiladi (spetsifikatsiya 11.1).
Mavjud bo'lmasa — standart kutubxonadagi scrypt (xotira-og'ir KDF) zaxira sifatida.
Ikkala format ham verify_password orqali tekshiriladi.
"""
import base64
import hashlib
import hmac
import secrets

try:  # pragma: no cover - muhitga bog'liq
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError

    _ph = PasswordHasher()
except ImportError:  # pragma: no cover
    _ph = None

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    if _ph is not None:
        return _ph.hash(password)
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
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


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """Sessiya tokeni bazada faqat hash ko'rinishida saqlanadi."""
    return hashlib.sha256(token.encode()).hexdigest()


def ip_digest(ip: str | None) -> str | None:
    return hashlib.sha256(ip.encode()).hexdigest()[:32] if ip else None
