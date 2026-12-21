"""Yengil himoya qatlami — bitta sof ASGI middleware (BaseHTTPMiddleware'dan tez, javob/so'rov tanasini buffer qilmaydi).

Nimalar qiladi (har so'rovga ~mikrosekundlar, tashqi kutubxonasiz):
  1. Xavfsizlik sarlavhalari (CSP, nosniff, clickjacking, HSTS, Permissions-Policy, COOP/CORP) va kesh siyosati.
  2. So'rov tanasi hajmi limiti (JSON 1 MB; fayl yuklash — media limiti) — xotirani to'ldirish hujumidan himoya.
  3. Origin tekshiruvi: o'zgartiruvchi so'rov (POST/PUT/PATCH/DELETE) boshqa saytdan kelsa rad etiladi (CSRF tokeniga qo'shimcha qatlam).
  4. RAMdagi sobit oynali tezlik limiti: foydalanuvchi (sessiya cookie) bo'yicha va umumiy IP bo'yicha alohida;
     sinf (bitta Wi-Fi/NAT ortidagi ko'p o'quvchi) bir-birini bloklamasligi uchun asosiy limit sessiya bo'yicha.
"""
import json
import os
import time

from .services import ops
from .config import Settings

CSP = ("default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self'; script-src 'self'; font-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
PERMISSIONS = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
SAFE = {"GET", "HEAD", "OPTIONS"}
MEDIA_UPLOAD = "/api/v1/media"
EXTRA_BODY = 2048
MAX_KEYS = 40_000


class _TooBig(Exception):
    pass


def _json(status: int, code: str, message: str, extra: list | None = None):
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
               (b"cache-control", b"no-store")] + (extra or [])
    return headers, body


class Limiter:
    """Sobit oyna (60 s). Kalit -> [oyna_raqami, son]. Xotira cheklangan: MAX_KEYS dan oshsa eski oynalar tozalanadi."""

    def __init__(self, win: int = 60):
        self.win, self.d = win, {}

    def hit(self, key: str, limit: int) -> int:
        """0 — ruxsat; aks holda necha soniyadan keyin qayta urinish mumkin."""
        now = time.monotonic()
        w = int(now // self.win)
        e = self.d.get(key)
        if e is None or e[0] != w:
            if len(self.d) > MAX_KEYS:        # xotira chegarasi: avval eski oynalar, bo'lmasa (kalitlar to'ldirib yuborilsa) hammasi tozalanadi
                self.d = {k: v for k, v in self.d.items() if v[0] == w}
                if len(self.d) > MAX_KEYS:
                    self.d = {}
            self.d[key] = [w, 1]
            return 0
        e[1] += 1
        if e[1] > limit:
            return max(1, int(self.win - (now % self.win)))
        return 0


class Guard:
    def __init__(self, app, cfg: Settings):
        self.app, self.cfg, self.lim = app, cfg, Limiter()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"]
        is_api = path.startswith("/api/")
        hdrs = {k: v for k, v in scope["headers"] if k in (b"origin", b"host", b"content-length", b"cookie", b"sec-fetch-site")}
        started = False
        t0 = time.perf_counter()
        rid = os.urandom(6).hex()                 # so'rov identifikatori: javob sarlavhasida va xato jurnalida (T-11)
        scope["bam_request_id"] = rid
        status_box = [0]

        async def send2(m):
            nonlocal started
            if m["type"] == "http.response.start":
                started = True
                status_box[0] = m["status"]
                hd = self._headers(scope, path, is_api, m.get("headers", []))
                if is_api:
                    hd.append((b"x-request-id", rid.encode()))
                    ops.observe((time.perf_counter() - t0) * 1000, m["status"])
                m = {**m, "headers": hd}
            await send(m)

        async def reply(status, code, msg, extra=None):
            h, b = _json(status, code, msg, extra)
            await send2({"type": "http.response.start", "status": status, "headers": h})
            await send2({"type": "http.response.body", "body": b})

        if is_api:
            # 1) Origin: o'zgartiruvchi so'rov faqat shu saytdan
            if method not in SAFE:
                origin = hdrs.get(b"origin")
                if origin is not None and not self._same_origin(origin.decode("latin-1"), hdrs.get(b"host", b"").decode("latin-1")):
                    return await reply(403, "bad_origin", "So'rov manbasi (Origin) noto'g'ri.")
                if origin is None and hdrs.get(b"sec-fetch-site") == b"cross-site":   # T-05: Origin yo'q bo'lsa ham brauzer "cross-site" desa rad
                    return await reply(403, "bad_origin", "So'rov manbasi noto'g'ri.")
            # 2) tezlik limiti
            wait = self._rate(scope, hdrs, method, path)
            if wait:
                return await reply(429, "rate_limited", "So'rovlar juda tez-tez. Birozdan keyin qayta urinib ko'ring.",
                                   [(b"retry-after", str(wait).encode())])
        # 3) tana hajmi
        limit = self._body_limit(method, path)
        if limit is not None:
            cl = hdrs.get(b"content-length")
            if cl and cl.isdigit() and int(cl) > limit:
                return await reply(413, "too_large", "So'rov hajmi juda katta.")
            got = 0
            inner = receive

            async def receive2():
                nonlocal got
                m = await inner()
                if m["type"] == "http.request":
                    got += len(m.get("body", b""))
                    if got > limit:
                        raise _TooBig
                return m
            receive = receive2
        try:
            await self.app(scope, receive, send2)
        except _TooBig:
            if not started:
                await reply(413, "too_large", "So'rov hajmi juda katta.")

    # ---- yordamchilar
    def _body_limit(self, method: str, path: str):
        if method in SAFE:
            return None
        if path == MEDIA_UPLOAD:
            return 52 * 1024 * 1024 + EXTRA_BODY     # media.MAX_UPLOAD (50 MB video) + zaxira
        return self.cfg.max_json_bytes

    @staticmethod
    def _same_origin(origin: str, host: str) -> bool:
        if not origin or origin == "null":
            return False
        try:
            o = origin.split("://", 1)[1].split("/", 1)[0].lower()
        except IndexError:
            return False
        strip = lambda x: x[:x.rfind(":")] if x.count(":") == 1 else x     # port'siz (IPv6 [::1] uchun tegmaydi)
        return strip(o) == strip(host.lower())

    def _rate(self, scope, hdrs, method: str, path: str) -> int:
        if path == "/api/v1/health":
            return 0
        c, cfg = scope.get("client"), self.cfg
        ip = c[0] if c else "-"
        # umumiy IP chegarasi (cookie soxtalashtirib aylanib o'tishga qarshi), keng: sinf/NAT ortidagi ko'p foydalanuvchi uchun
        w = self.lim.hit("i|" + ip, cfg.rate_api * 5)
        if w:
            return w
        if path == "/api/v1/auth/login":
            return self.lim.hit("l|" + ip, cfg.rate_login)
        if path == MEDIA_UPLOAD and method == "POST":
            w = self.lim.hit("u|" + ip, cfg.rate_upload)
            if w:
                return w
        ck = hdrs.get(b"cookie")
        actor = ("s|" + self._sess(ck.decode("latin-1"))) if ck and b"bam_session=" in ck else ("a|" + ip)
        w = self.lim.hit(actor, cfg.rate_api)
        if w or method in SAFE:
            return w
        return self.lim.hit("w" + actor, cfg.rate_write)

    @staticmethod
    def _sess(cookie: str) -> str:
        i = cookie.find("bam_session=") + 12
        j = cookie.find(";", i)
        return cookie[i:j if j > 0 else len(cookie)][:64]

    def _headers(self, scope, path: str, is_api: bool, raw: list) -> list:
        have = {k.lower() for k, _ in raw}
        out = [(k, v) for k, v in raw if k.lower() != b"server"]

        def add(name: bytes, value: str):
            if name not in have:
                out.append((name, value.encode()))
        add(b"x-content-type-options", "nosniff")
        add(b"x-frame-options", "DENY")
        add(b"referrer-policy", "same-origin")
        add(b"permissions-policy", PERMISSIONS)
        add(b"cross-origin-opener-policy", "same-origin")
        add(b"cross-origin-resource-policy", "same-origin")
        if scope.get("scheme") == "https":
            add(b"strict-transport-security", "max-age=31536000")
        if not path.startswith(("/docs", "/openapi")):
            add(b"content-security-policy", CSP)
        if is_api:
            if not path.startswith("/api/v1/media/"):
                add(b"cache-control", "no-store")
        elif b"cache-control" not in have:
            q = scope.get("query_string", b"")
            if (q.startswith(b"v=") or b"&v=" in q) and path.startswith(("/js/", "/css/")):
                add(b"cache-control", "public, max-age=31536000, immutable")
            elif path.startswith(("/favicon", "/apple-touch-icon")):
                add(b"cache-control", "public, max-age=604800")
            else:
                add(b"cache-control", "no-cache")
        return out
