"""Xavfsizlik testlari: Guard (ASGI) qatlami, brute-force himoyasi, fayl yuklash, tozalash.
Guard framework'siz, to'g'ridan-to'g'ri ASGI orqali sinaladi (tez va muhitga bog'liq emas)."""
import asyncio
import hashlib
import json
import os

import pytest

from app import security
from app.config import Settings
from app.guard import CSP, Guard, Limiter
from app.services import auth, maintenance, media
from conftest import CFG, PW, code_of


def run(coro):
    return asyncio.run(coro)


SEEN = {"called": False}


async def _app(scope, receive, send):
    SEEN["called"] = True
    while True:
        m = await receive()
        if m["type"] == "http.request" and not m.get("more_body"):
            break
    await send({"type": "http.response.start", "status": 200, "headers": [(b"server", b"uvicorn")]})
    await send({"type": "http.response.body", "body": b"ok"})


def G(**kw):
    return Guard(_app, Settings(**kw))


def call(guard, method="GET", path="/api/v1/x", headers=None, body=b"", chunks=None, scheme="http", client=("1.2.3.4", 1)):
    """Guard'ni dummy ilova bilan chaqiradi: (status, headers, app_chaqirildimi)."""
    SEEN["called"] = False
    seen = SEEN

    hs = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    if chunks is None:
        chunks = [body]
    if body and "content-length" not in (headers or {}):
        hs.append((b"content-length", str(len(body)).encode()))
    scope = {"type": "http", "method": method, "path": path, "headers": hs, "client": client, "scheme": scheme, "query_string": b""}
    queue = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]
    out = {}

    async def receive():
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"], out["headers"] = m["status"], {k.decode(): v.decode() for k, v in m["headers"]}

    run(guard(scope, receive, send))
    return out["status"], out["headers"], SEEN["called"]


@pytest.fixture()
def guard():
    return G(rate_api=5, rate_write=3, rate_login=2, max_json_bytes=100)


def test_security_headers_present_and_server_hidden(guard):
    st, h, _ = call(G(), path="/app")
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert h["content-security-policy"] == CSP and "googleapis" not in CSP and "'unsafe-inline'" not in CSP
    assert "frame-ancestors 'none'" in CSP and "object-src 'none'" in CSP and "base-uri 'none'" in CSP
    assert h["permissions-policy"].startswith("camera=()") and h["cross-origin-opener-policy"] == "same-origin"
    assert "server" not in h and "strict-transport-security" not in h          # HTTP'da HSTS yo'q
    assert call(G(), path="/app", scheme="https")[1]["strict-transport-security"].startswith("max-age=")
    assert call(G(), path="/api/v1/me")[1]["cache-control"] == "no-store"


def test_origin_check_blocks_cross_site_writes(guard):
    g = G()
    hdr = {"host": "avto.uz", "content-length": "0"}
    assert call(g, "POST", headers={**hdr, "origin": "https://evil.example"})[0] == 403
    assert call(g, "POST", headers={**hdr, "origin": "null"})[0] == 403
    assert call(g, "POST", headers={**hdr, "origin": "https://avto.uz"})[0] == 200
    assert call(g, "POST", headers=hdr)[0] == 200                                # Origin yo'q (eski klient): CSRF tokeni baribir talab qilinadi
    assert call(g, "GET", headers={**hdr, "origin": "https://evil.example"})[0] == 200   # o'qish so'rovlari to'sqinlik qilinmaydi


def test_body_size_limit_content_length_and_chunked(guard):
    st, _, called = call(guard, "POST", body=b"x" * 500)
    assert st == 413 and not called                                              # ilovaga yetmasdan rad etiladi
    st, _, _ = call(guard, "POST", headers={"content-length": "10"}, chunks=[b"x" * 60, b"x" * 60])   # yolg'on/chunked: oqimda sanaladi
    assert st == 413
    assert call(guard, "POST", body=b"{}")[0] == 200
    big = G()
    assert call(big, "POST", path="/api/v1/media", headers={"content-length": str(60 * 1024 * 1024)})[0] == 413


def test_rate_limit_is_per_session_so_classmates_do_not_block_each_other(guard):
    ck = lambda n: {"cookie": f"bam_session=tok{n}"}
    codes = [call(guard, headers=ck(1))[0] for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[5] == 429                            # 1-sessiya limitga yetdi
    assert call(guard, headers=ck(2))[0] == 200                                  # xuddi shu IP, boshqa sessiya — ta'sir yo'q
    st, h, _ = call(guard, headers=ck(1))
    assert st == 429 and int(h["retry-after"]) >= 1
    assert call(guard, path="/api/v1/health")[0] == 200                          # health limitdan ozod
    assert call(guard, path="/js/app.js")[0] == 200                              # statik fayllar API limitiga kirmaydi


def test_login_and_write_buckets(guard):
    assert [call(guard, "POST", path="/api/v1/auth/login", body=b"{}")[0] for _ in range(3)] == [200, 200, 429]
    g = G(rate_api=100, rate_write=3)
    assert [call(g, "POST", headers={"cookie": "bam_session=a"}, body=b"{}")[0] for _ in range(4)] == [200, 200, 200, 429]


def test_limiter_memory_is_bounded(monkeypatch):
    import app.guard as gd
    monkeypatch.setattr(gd, "MAX_KEYS", 100)
    lim = Limiter()
    for i in range(1000):
        lim.hit(f"ip{i}", 10)
    assert len(lim.d) <= 101


def test_failed_logins_cannot_lock_victim_out_from_other_ip(w):
    db = w.db
    for _ in range(CFG.max_failed_logins):
        assert code_of(auth.login, db, CFG, "ali", "xato-parol", "6.6.6.6") == "invalid_credentials"
    assert code_of(auth.login, db, CFG, "ali", "xato-parol", "6.6.6.6") == "too_many_attempts"   # hujumchi IP bloklandi
    assert code_of(auth.login, db, CFG, "ali", "Temp-pass-1", "6.6.6.6") == "too_many_attempts"
    assert auth.login(db, CFG, "ali", "Temp-pass-1", "9.9.9.9")["user"]["username"] == "ali"       # haqiqiy egasi o'z IP'sidan kira oladi


def test_distributed_and_spraying_attacks_are_limited(w):
    db, m = w.db, CFG.max_failed_logins
    for i in range(m * 4):                                  # bitta login, ko'p IP
        code_of(auth.login, db, CFG, "vali", "x", f"10.0.0.{i}")
    assert code_of(auth.login, db, CFG, "vali", "Temp-pass-1", "10.0.1.1") == "too_many_attempts"
    db.execute("DELETE FROM login_attempts")
    for i in range(m * 20):                                 # bitta IP, ko'p login (password spraying)
        code_of(auth.login, db, CFG, f"user{i}", "x", "7.7.7.7")
    assert code_of(auth.login, db, CFG, "sami", "Temp-pass-1", "7.7.7.7") == "too_many_attempts"
    assert auth.login(db, CFG, "sami", "Temp-pass-1", "8.8.8.8")["user"]["username"] == "sami"


def test_unknown_user_and_wrong_password_look_identical(w):
    a = code_of(auth.login, w.db, CFG, "yoq-odam", "x", "1.1.1.1")
    b = code_of(auth.login, w.db, CFG, "ali", "x", "1.1.1.2")
    assert a == b == "invalid_credentials"


def test_password_helpers():
    h = security.hash_password("Parol-12345")
    assert security.verify_password("Parol-12345", h) and not security.verify_password("boshqa", h)
    assert not security.verify_password("x", "plaintext") and not security.verify_password("x", "$argon2id$bad")
    assert security.same("abc", "abc") and not security.same("abc", "abd") and not security.same("", "x")
    assert not security.needs_rehash(h)


@pytest.mark.skipif(security._ph is None, reason="argon2-cffi o'rnatilmagan")
def test_old_heavy_argon2_hash_is_upgraded_on_login(w):
    from argon2 import PasswordHasher
    old = PasswordHasher().hash("Temp-pass-1")           # kutubxona standarti (64 MiB) — og'ir
    w.db.execute("UPDATE users SET password_hash=? WHERE username='ali'", (old,))
    assert security.needs_rehash(old)
    auth.login(w.db, CFG, "ali", "Temp-pass-1", "1.1.1.1")
    new = w.db.execute("SELECT password_hash FROM users WHERE username='ali'").fetchone()[0]
    assert new != old and not security.needs_rehash(new) and security.verify_password("Temp-pass-1", new)


def test_prune_security_removes_only_old_rows(w):
    db = w.db
    db.execute("INSERT INTO login_attempts(username,ip_hash,success,attempted_at) VALUES ('a','x',0,'2020-01-01T00:00:00.000000Z')")
    code_of(auth.login, db, CFG, "ali", "x", "1.1.1.1")                       # yangi urinish
    r = maintenance.prune_security(db)
    assert r["login_attempts"] == 1 and db.execute("SELECT COUNT(*) FROM login_attempts").fetchone()[0] == 1


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_streamed_upload_validates_and_stores_by_hash(w, tmp_path):
    mdir = str(tmp_path / "m")
    os.makedirs(mdir)
    tmp = os.path.join(mdir, ".up-1.part")
    open(tmp, "wb").write(PNG)
    r = media.save_file(w.db, mdir, w.f, "<b>../../evil\".png", tmp, len(PNG), hashlib.sha256(PNG).hexdigest(), PNG[:32])
    assert r["kind"] == "image" and "<" not in r["filename"] and ">" not in r["filename"] and '"' not in r["filename"] and ".." not in r["filename"].replace("evil", "")
    d = hashlib.sha256(PNG).hexdigest()
    assert os.path.isfile(os.path.join(mdir, d[:2], d + ".png")) and not os.path.exists(tmp)
    tmp2 = os.path.join(mdir, ".up-2.part")
    open(tmp2, "wb").write(PNG)
    media.save_file(w.db, mdir, w.f, "again.png", tmp2, len(PNG), d, PNG[:32])    # ikkinchi nusxa diskka yozilmaydi
    assert not os.path.exists(tmp2)
    assert code_of(media.save_file, w.db, mdir, w.f, "x.png", tmp2, 10, "a" * 64, b"<svg onload=alert(1)>") == "unsupported_media"
    assert code_of(media.classify, b"%PDF-" + b"0" * 30, 21 * media.MB) == "too_large"


def test_secure_defaults():
    s = Settings()
    assert s.docs_enabled is False                           # API hujjati standart bo'yicha yopiq
    assert s.max_failed_logins <= 5 and s.session_idle_min <= 240 and s.min_password_len >= 8
