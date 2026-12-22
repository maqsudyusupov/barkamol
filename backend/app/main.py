import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.applications import Starlette
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import APP_NAME, APP_VERSION
from .config import get_settings
from .db import acquire, connect, init_db, release
from .errors import ServiceError
from .guard import Guard
from .routers import auth, battles, content, founder, notifications, profile, site, social, student, teacher
from .routers import media as media_router
from .services import battles as battles_svc, exam, maintenance, ops, reminders, site as site_svc, telegram as tg


_last_prune = 0.0


def _sweep_once(path: str) -> None:
    global _last_prune
    conn = acquire(path)
    try:
        exam.expire_overdue(conn)
        battles_svc.tick(conn)       # Battle: muddat va nofaollik qoidalari
        if time.monotonic() - _last_prune > 3600:      # soatiga bir marta: eski login urinishlari/sessiyalar tozalanadi
            _last_prune = time.monotonic()
            maintenance.prune_security(conn)
            ops.prune_errors(conn)
    finally:
        release(path, conn)


def _record_job_failure(path: str, name: str, exc: BaseException) -> None:
    streak = ops.job_fail(name, exc)
    logging.getLogger("barkamol").error("Fon vazifasi '%s' xatosi (ketma-ket %s): %s", name, streak, type(exc).__name__)
    conn = acquire(path)
    try:
        ops.log_error(conn, "job", f"{name}: {type(exc).__name__}: {str(exc)[:150]}", exc=exc)
        if streak in (3, 20):   # ketma-ket xatoda Dasturchiga Telegram ogohlantirishi
            tg.alert_developers(conn, get_settings(), f"fon vazifasi '{name}' {streak} marta ketma-ket xato berdi: {type(exc).__name__}", key=f"job-{name}")
    finally:
        release(path, conn)


async def _sweeper(path: str) -> None:
    """Muddati o'tgan imtihon urinishlarini har 30 soniyada yopadi (klient yopilgan bo'lsa ham). Xatolar jurnalga yoziladi (T-10)."""
    while True:
        await asyncio.sleep(30)
        try:
            await asyncio.to_thread(_sweep_once, path)
            ops.job_ok("sweeper")
        except Exception as e:   # fon vazifasi ilovani yiqitmasligi kerak, lekin xato ko'rinadigan bo'lishi shart
            try:
                await asyncio.to_thread(_record_job_failure, path, "sweeper", e)
            except Exception:
                pass


async def _telegram_poller(path: str) -> None:
    cfg = get_settings()
    offset = None
    while True:
        def once():
            conn = acquire(path)
            try:
                return tg.poll_once(conn, cfg, offset)
            finally:
                release(path, conn)
        try:
            new = await asyncio.to_thread(once)
            offset = new
            ops.job_ok("telegram")
        except Exception as e:
            ops.job_fail("telegram", e)
        await asyncio.sleep(1)


async def _reminder_loop(path: str) -> None:
    """O-08: har 5 daqiqada Telegram eslatmalarini yuboradi (faqat bot sozlangan bo'lsa)."""
    cfg = get_settings()
    await asyncio.sleep(20)
    while True:
        def once():
            conn = acquire(path)
            try:
                return reminders.run(conn, cfg)
            finally:
                release(path, conn)
        try:
            await asyncio.to_thread(once)
            ops.job_ok("reminders")
        except Exception as e:
            try:
                await asyncio.to_thread(_record_job_failure, path, "reminders", e)
            except Exception:
                pass
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_settings()
    try:
        os.umask(0o077)        # yangi fayllar (baza, media, zaxira) faqat xizmat egasi uchun o'qiladi
    except Exception:
        pass
    conn = connect(cfg.db_path)
    init_db(conn)
    site_svc.record_version(conn, APP_VERSION)
    conn.close()
    task = asyncio.create_task(_sweeper(cfg.db_path))
    tasks = [task]
    if tg.enabled(cfg):
        tasks.append(asyncio.create_task(_telegram_poller(cfg.db_path)))
        tasks.append(asyncio.create_task(_reminder_loop(cfg.db_path)))
    yield
    for t in tasks:
        t.cancel()


class _App(FastAPI):
    """Yangi FastAPI versiyalarida `__call__` ichki telemetriyani (OpenTelemetry) chaqiradi; muhitda opentelemetry versiyasi mos kelmasa
    HAR so'rov 500 xato beradi (get_logger() takes 1 positional argument...). Telemetriya kerak emas — to'g'ridan-to'g'ri Starlette chaqiriladi."""

    async def __call__(self, scope, receive, send) -> None:
        """Eng tashqi qatlam — Guard (sarlavhalar, hajm limiti, Origin, tezlik limiti; app/guard.py). Sof ASGI, framework'dan mustaqil."""
        g = self.__dict__.get("_guard")
        if g is None:
            g = self.__dict__["_guard"] = Guard(self._dispatch, get_settings())
        await g(scope, receive, send)

    async def _dispatch(self, scope, receive, send) -> None:
        if not isinstance(self, Starlette):      # (faqat sinov muhiti uchun himoya; haqiqiy FastAPI doim Starlette'dan meros oladi)
            return await super().__call__(scope, receive, send)
        if getattr(self, "root_path", ""):
            scope["root_path"] = self.root_path
        await Starlette.__call__(self, scope, receive, send)


app = _App(title=APP_NAME, version=APP_VERSION, lifespan=lifespan,
              docs_url="/docs" if get_settings().docs_enabled else None, redoc_url=None,
              openapi_url="/openapi.json" if get_settings().docs_enabled else None)


@app.exception_handler(ServiceError)
async def service_error_handler(_: Request, exc: ServiceError):
    return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message}})


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    """API xatolari JSON bo'lib qoladi; mavjud bo'lmagan sahifa uchun chiroyli 404 sahifa ko'rsatiladi."""
    if exc.status_code == 404 and not request.url.path.startswith("/api/"):
        page = os.path.join(_frontend, "404.html")
        if os.path.isfile(page):
            return FileResponse(page, status_code=404, media_type="text/html")
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "error")
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": code, "message": "So'rov bajarilmadi." if exc.status_code != 404 else "Topilmadi."}})


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": "validation",
                                                             "message": "Kiritilgan ma'lumotlar noto'g'ri yoki to'liq emas."}})


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    """Kutilmagan xato: ichki tafsilot (stack, SQL, yo'l) foydalanuvchiga HECH QACHON ko'rsatilmaydi; faqat umumiy xabar."""
    rid = request.scope.get("bam_request_id")
    logging.getLogger("barkamol").error("Kutilmagan xato [%s]: %s %s -> %s", rid, request.method, request.url.path, type(exc).__name__)
    try:   # T-11: serverdagi jurnalga (stack bilan) yoziladi; foydalanuvchiga faqat so'rov identifikatori beriladi
        conn = acquire(get_settings().db_path)
        try:
            ops.log_error(conn, "http500", f"{type(exc).__name__}: {str(exc)[:150]}", request_id=rid, method=request.method, path=request.url.path, exc=exc)
        finally:
            release(get_settings().db_path, conn)
    except Exception:
        pass
    return JSONResponse(status_code=500, content={"error": {"code": "server_error", "request_id": rid,
                                                             "message": "Ichki xato. Birozdan keyin qayta urinib ko'ring." + (f" (kod: {rid})" if rid else "")}})


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


for r in (auth, founder, content, teacher, student, battles, social, notifications, media_router, profile, site):
    app.include_router(r.router)

_frontend = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", get_settings().frontend_dir))


@app.get("/api/{rest:path}")
def api_not_found(rest: str):
    raise ServiceError(404, "not_found", "Topilmadi.")


_page_cache: dict[str, str] = {}


def _versioned_page(name: str) -> HTMLResponse:
    """HTML ichidagi js/css havolalariga ?v=<versiya> qo'shadi (bir marta o'qiladi, xotirada saqlanadi)."""
    html = _page_cache.get(name)
    if html is None:
        import re
        with open(os.path.join(_frontend, name), encoding="utf-8") as f:
            html = re.sub(r'((?:src|href)="(?:js|css)/[^"?]+)"', lambda m: f'{m.group(1)}?v={APP_VERSION}"', f.read())
        _page_cache[name] = html
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/sw.js")
def service_worker():
    """Oflayn rejim: statik fayllarni keshlaydi (API hech qachon keshlanmaydi). Versiya o'zgarsa kesh yangilanadi."""
    with open(os.path.join(_frontend, "sw.js"), encoding="utf-8") as f:
        body = f.read().replace("__VERSION__", APP_VERSION)
    return Response(body, media_type="text/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/app")
def app_page():
    """Shaxsiy kabinet (kirish sahifasi shu yerda)."""
    return _versioned_page("app.html")


@app.get("/")
def landing_page():
    """Bosh sahifa (landing)."""
    return _versioned_page("index.html")


if os.path.isdir(_frontend):
    app.mount("/", StaticFiles(directory=_frontend, html=True), name="frontend")
