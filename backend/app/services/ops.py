"""Kuzatuv va ogohlantirish: xato jurnali, fon vazifalari holati, so'rov kechikishi, tizim salomatligi, zaxira holati.

Maxfiylik: jurnalga stack trace (faqat serverdagi `detail`, Dasturchi paneli uchun) va so'rov identifikatori yoziladi; parol, cookie, so'rov tanasi YOZILMAYDI.
"""
import os
import shutil
import statistics
import threading
import time
import traceback
from collections import deque
from datetime import datetime, timezone

from .. import APP_VERSION
from ..db import utcnow

_lock = threading.Lock()
_latency: deque = deque(maxlen=1000)           # (ms, status) — so'nggi 1000 so'rov
JOBS: dict[str, dict] = {}                     # fon vazifalari: {"last_ok","last_error","last_error_at","runs","errors","fail_streak"}
_started = time.time()


# ------------------------------------------------------------------ so'rov kechikishi
def observe(ms: float, status: int) -> None:
    _latency.append((ms, status))


def latency_stats() -> dict:
    with _lock:
        vals = sorted(x[0] for x in _latency)
        errs = sum(1 for x in _latency if x[1] >= 500)
    if not vals:
        return {"count": 0, "p50_ms": None, "p95_ms": None, "errors_5xx": 0}
    q = lambda p: round(vals[min(len(vals) - 1, int(len(vals) * p))], 1)
    return {"count": len(vals), "p50_ms": q(0.50), "p95_ms": q(0.95), "errors_5xx": errs}


# ------------------------------------------------------------------ fon vazifalari
def job_ok(name: str) -> None:
    j = JOBS.setdefault(name, {"runs": 0, "errors": 0, "fail_streak": 0, "last_ok": None, "last_error": None, "last_error_at": None})
    j["runs"] += 1; j["fail_streak"] = 0; j["last_ok"] = utcnow()


def job_fail(name: str, exc: BaseException) -> int:
    j = JOBS.setdefault(name, {"runs": 0, "errors": 0, "fail_streak": 0, "last_ok": None, "last_error": None, "last_error_at": None})
    j["runs"] += 1; j["errors"] += 1; j["fail_streak"] += 1
    j["last_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"; j["last_error_at"] = utcnow()
    return j["fail_streak"]


# ------------------------------------------------------------------ xato jurnali
def log_error(conn, kind: str, message: str, *, request_id=None, method=None, path=None, user_id=None, exc: BaseException | None = None) -> None:
    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-4000:] if exc else None
    try:
        conn.execute("INSERT INTO error_log(at,request_id,kind,method,path,user_id,message,detail) VALUES (?,?,?,?,?,?,?,?)",
                     (utcnow(), request_id, kind, method, (path or "")[:200], user_id, message[:300], detail))
    except Exception:   # jurnal o'zi hech qachon xato bermasin
        pass


def recent_errors(conn, limit: int = 100, kind: str | None = None, q: str | None = None) -> list[dict]:
    sql, args = "SELECT id,at,request_id,kind,method,path,user_id,message,detail FROM error_log", []
    cond = []
    if kind:
        cond.append("kind=?"); args.append(kind)
    if q:
        cond.append("(message LIKE ? OR path LIKE ? OR request_id=?)"); args += [f"%{q}%", f"%{q}%", q]
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    return [dict(r) for r in conn.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, max(1, min(limit, 500))))]


def prune_errors(conn, days: int = 30) -> None:
    conn.execute("DELETE FROM error_log WHERE at < strftime('%Y-%m-%dT%H:%M:%fZ','now',?)", (f"-{days} days",))


# ------------------------------------------------------------------ zaxira holati (deploy/backup.sh yozadigan status.json)
def backup_status(cfg) -> dict:
    import json
    path = os.path.join(cfg.data_dir, "backups", "status.json")
    out = {"configured": os.path.isdir(os.path.join(cfg.data_dir, "backups")), "last_ok": None, "age_hours": None, "verified": None,
           "telegram_sent": None, "offsite": False, "problem": None}
    try:
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        out.update({k: st.get(k) for k in ("last_ok", "verified", "telegram_sent", "offsite", "last_error", "size_bytes")})
        if st.get("last_ok"):
            out["age_hours"] = round((datetime.now(timezone.utc) - datetime.fromisoformat(st["last_ok"].replace("Z", "+00:00"))).total_seconds() / 3600, 1)
    except FileNotFoundError:
        out["problem"] = "Zaxira hali bir marta ham olinmagan (status.json yo'q)."
    except Exception:
        out["problem"] = "Zaxira holati fayli o'qilmadi."
    if not out["problem"]:
        if out["age_hours"] is None or out["age_hours"] > 36:
            out["problem"] = "Oxirgi muvaffaqiyatli zaxira 36 soatdan eski."
        elif out.get("last_error"):
            out["problem"] = f"Oxirgi zaxirada xato: {out['last_error']}"
        elif out["verified"] is False:
            out["problem"] = "Zaxira tiklash sinovidan o'tmadi."
        elif not out["offsite"]:
            out["problem"] = "Zaxira faqat shu serverda (Telegram/tashqi nusxa yuborilmagan)."
    return out


# ------------------------------------------------------------------ umumiy salomatlik
def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def health_report(conn, cfg) -> dict:
    from ..config import content_path_for
    cpath = content_path_for(cfg.db_path)
    du = shutil.disk_usage(cfg.data_dir if os.path.isdir(cfg.data_dir) else os.path.dirname(os.path.abspath(cfg.db_path)))
    free_pct = round(100 * du.free / du.total, 1)
    try:
        sv = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
    except Exception:
        sv = None
    errs24 = conn.execute("SELECT COUNT(*) FROM error_log WHERE at > strftime('%Y-%m-%dT%H:%M:%fZ','now','-1 day')").fetchone()[0]
    sweeper = JOBS.get("sweeper")
    sw_problem = None
    if sweeper is None:
        sw_problem = "Fon vazifasi hali ishga tushmagan."
    else:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(sweeper["last_ok"].replace("Z", "+00:00"))).total_seconds() if sweeper["last_ok"] else None
        if age is None or age > 30:
            sw_problem = f"Fon vazifasi {'ishlamayapti' if age is None else f'{int(age)} soniyadan beri muvaffaqiyatsiz'}: {sweeper.get('last_error') or ''}".strip()
    bk = backup_status(cfg)
    problems = [p for p in (sw_problem, bk["problem"], "Diskda joy 10% dan kam." if free_pct < 10 else None,
                            "Oxirgi sutkada 5 dan ko'p server xatosi." if errs24 > 5 else None) if p]
    return {
        "status": "ok" if not problems else "warning", "problems": problems, "version": APP_VERSION, "schema_version": sv,
        "uptime_hours": round((time.time() - _started) / 3600, 2),
        "db": {"accounts_mb": round(_size(cfg.db_path) / 1048576, 1), "accounts_wal_mb": round(_size(cfg.db_path + "-wal") / 1048576, 1),
               "content_mb": round(_size(cpath) / 1048576, 1), "content_wal_mb": round(_size(cpath + "-wal") / 1048576, 1)},
        "disk": {"free_percent": free_pct, "free_gb": round(du.free / 1073741824, 1)},
        "latency": latency_stats(), "errors_24h": errs24, "jobs": {k: dict(v) for k, v in JOBS.items()}, "sweeper": {**(sweeper or {}), "problem": sw_problem}, "backup": bk,
        "active_sessions": conn.execute("SELECT COUNT(*) FROM user_sessions WHERE revoked_at IS NULL").fetchone()[0],
        "battles_active": conn.execute("SELECT COUNT(*) FROM battles WHERE status IN ('lobby','active')").fetchone()[0]
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='battles'").fetchone() else 0,
    }
