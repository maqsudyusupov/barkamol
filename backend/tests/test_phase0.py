"""Audit hisobotidagi Faza 0: parol siyosati, CSV himoyasi, monitoring, Telegram bog'lash, zaxira holati."""
import json
import os

import pytest

from app.config import Settings
from app.services import auth, ops, reports, telegram
from conftest import CFG, PW, code_of


def test_t01_change_password_enforces_role_length(w):
    db, f = w.db, w.f
    assert code_of(auth.change_password, db, CFG, f, PW, "Short1234") == "weak_password"        # Boshqaruvchi: kamida 12
    assert code_of(auth.change_password, db, CFG, f, PW, "123456789012") == "weak_password"     # keng tarqalgan / oddiy
    auth.change_password(db, CFG, f, PW, "Yangi-kuchli-parol-77")
    assert code_of(auth.change_password, db, CFG, f, "Yangi-kuchli-parol-77", "Yangi-kuchli-parol-77") == "weak_password"   # eskisi bilan bir xil


def test_t01_common_passwords_rejected_for_all_roles():
    for pw in ("12345678", "password", "qwerty123", "11111111", "aaaaaaaa", "Password1".lower()):
        with pytest.raises(Exception):
            auth._check_password_policy(pw, CFG, "student")
    auth._check_password_policy("Ali-2026-uchun", CFG, "student")


def test_t04_csv_formula_injection(w):
    assert reports.safe_cell("=1+1") == "'=1+1" and reports.safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert reports.safe_cell("+998") == "'+998" and reports.safe_cell("-5 so'm") == "'-5 so'm"
    assert reports.safe_cell(-5) == -5 and reports.safe_cell("Oddiy") == "Oddiy"
    # ism formulaga o'xshasa, eksportda xavfsizlanadi
    w.db.execute("UPDATE students SET first_name='=cmd|x' WHERE user_id=?", (w.s1,))
    out = reports.expenses_csv(w.db)
    assert out.splitlines()[0].startswith("Sana")


def test_t10_job_tracking_and_health(w, tmp_path):
    ops.JOBS.pop("sweeper", None)
    cfg = Settings(db_path=str(tmp_path / "x.db"), data_dir=str(tmp_path))
    h0 = ops.health_report(w.db, cfg)
    assert h0["status"] == "warning" and any("Fon vazifasi" in p for p in h0["problems"])
    ops.job_ok("sweeper")
    assert ops.JOBS["sweeper"]["fail_streak"] == 0
    assert ops.job_fail("sweeper", RuntimeError("boom")) == 1 and ops.job_fail("sweeper", RuntimeError("boom")) == 2
    ops.job_ok("sweeper")
    assert ops.JOBS["sweeper"]["fail_streak"] == 0


def test_t11_error_log_and_latency(w):
    try:
        1 / 0
    except ZeroDivisionError as e:
        ops.log_error(w.db, "http500", "ZeroDivisionError", request_id="abc123", method="GET", path="/api/v1/x", exc=e)
    rows = ops.recent_errors(w.db, q="abc123")
    assert rows and rows[0]["request_id"] == "abc123" and "ZeroDivisionError" in rows[0]["detail"]
    ops._latency.clear()
    for i in range(100):
        ops.observe(float(i), 200)
    ops.observe(900.0, 500)
    st = ops.latency_stats()
    assert st["count"] == 101 and st["errors_5xx"] == 1 and st["p95_ms"] >= 90


def test_t09_backup_status_file(tmp_path):
    cfg = Settings(db_path=str(tmp_path / "a.db"), data_dir=str(tmp_path))
    assert ops.backup_status(cfg)["problem"]                                   # papka ham, status ham yo'q
    (tmp_path / "backups").mkdir()
    assert "bir marta ham" in ops.backup_status(cfg)["problem"]
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    st = {"last_ok": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "verified": True, "telegram_sent": True, "offsite": True, "last_error": None}
    (tmp_path / "backups" / "status.json").write_text(json.dumps(st))
    assert ops.backup_status(cfg)["problem"] is None
    st["last_ok"] = (now - timedelta(hours=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (tmp_path / "backups" / "status.json").write_text(json.dumps(st))
    assert "36 soat" in ops.backup_status(cfg)["problem"]
    st.update(last_ok=now.strftime("%Y-%m-%dT%H:%M:%SZ"), offsite=False)
    (tmp_path / "backups" / "status.json").write_text(json.dumps(st))
    assert "faqat shu serverda" in ops.backup_status(cfg)["problem"]


def test_telegram_link_flow_without_network(w, monkeypatch):
    cfg = Settings(telegram_token="TEST:TOKEN", telegram_bot_username="TestBot")
    sent = []
    monkeypatch.setattr(telegram, "send_message", lambda c, chat, text: sent.append((chat, text)) or True)
    db = w.db
    assert telegram.status(db, cfg, w.s1)["linked"] is False
    code = telegram.create_link_code(db, cfg, w.s1)["code"]
    telegram.handle_update(db, cfg, {"message": {"chat": {"id": 555, "type": "private"}, "text": "/start WRONG1"}})
    assert telegram.status(db, cfg, w.s1)["linked"] is False
    telegram.handle_update(db, cfg, {"message": {"chat": {"id": 555, "type": "private"}, "text": f"/start {code}"}})
    assert telegram.status(db, cfg, w.s1)["linked"] is True and telegram.chat_of(db, w.s1) == "555"
    telegram.handle_update(db, cfg, {"message": {"chat": {"id": 999, "type": "group"}, "text": f"/start {code}"}})   # guruhdan emas
    assert telegram.send_to_user(db, cfg, w.s1, "salom") is True and sent[-1] == ("555", "salom")
    telegram.set_reminders(db, w.s1, False)
    assert telegram.send_to_user(db, cfg, w.s1, "eslatma", reminder=True) is False
    # Dasturchiga ogohlantirish faqat developer akkauntlariga
    assert telegram.alert_developers(db, cfg, "test", key="k1") == 0
    telegram.handle_update(db, cfg, {"message": {"chat": {"id": 555, "type": "private"}, "text": "/stop"}})
    assert telegram.status(db, cfg, w.s1)["linked"] is False
    assert code_of(telegram.create_link_code, db, Settings(), w.s1) == "telegram_off"
