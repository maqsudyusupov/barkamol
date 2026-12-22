"""O-08: Telegram eslatmalari — dars vaqti, to'lov qoldig'i, kunlik maqsad va ustoz/ma'muriyat xabarlari.
Faqat Telegram'ni ulagan va eslatmalarni o'chirmagan foydalanuvchilarga; har bir eslatma `reminder_log` orqali bir martadan ortiq yuborilmaydi."""
from datetime import datetime, timedelta, timezone

from ..db import tx, utcnow
from ..errors import ServiceError
from . import finance, settings as sysset, telegram as tg
from .common import TZ, need

WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
LESSON_LEAD_MIN = 60
GOAL_HOUR = 19      # shundan keyin bugun hech narsa yechmagan o'quvchiga eslatma


def _once(conn, user_id: int, kind: str, ref: str) -> bool:
    """True — bu eslatma hali yuborilmagan (va endi belgilandi)."""
    try:
        conn.execute("INSERT INTO reminder_log(user_id,kind,ref,sent_at) VALUES (?,?,?,?)", (user_id, kind, ref, utcnow()))
        return True
    except Exception:
        return False


def _send(conn, cfg, user_id: int, kind: str, ref: str, text: str) -> int:
    if not _once(conn, user_id, kind, ref):
        return 0
    return 1 if tg.send_to_user(conn, cfg, user_id, text, reminder=True) else 0


# ---- dars jadvali (Boshqaruvchi belgilaydi)
def get_schedule(conn, group_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id,weekday,start_time,note FROM group_schedule WHERE group_id=? ORDER BY weekday,start_time", (group_id,))]


def set_schedule(conn, actor_id: int, group_id: int, items: list[dict]) -> list[dict]:
    need(conn.execute("SELECT 1 FROM groups WHERE id=?", (group_id,)).fetchone(), 404, "not_found", "Guruh topilmadi.")
    need(len(items) <= 14, 422, "validation", "Jadval juda uzun.")
    clean = []
    for it in items:
        wd, tm = it.get("weekday"), str(it.get("start_time") or "")
        try:
            hh, mm = tm.split(":"); ok = isinstance(wd, int) and 0 <= wd <= 6 and 0 <= int(hh) <= 23 and 0 <= int(mm) <= 59 and len(tm) == 5
        except ValueError:
            ok = False
        need(ok, 422, "validation", "Hafta kuni (0–6) va vaqt (SS:DD) noto'g'ri.")
        clean.append((group_id, wd, tm, (it.get("note") or "").strip()[:100] or None))
    with tx(conn):
        conn.execute("DELETE FROM group_schedule WHERE group_id=?", (group_id,))
        conn.executemany("INSERT OR IGNORE INTO group_schedule(group_id,weekday,start_time,note) VALUES (?,?,?,?)", clean)
        from . import audit
        audit.log(conn, actor_id, "group.schedule", "group", group_id, after={"slots": len(clean)})
    return get_schedule(conn, group_id)


# ---- asosiy ish
def run(conn, cfg, now: datetime | None = None) -> dict:
    """Bir marta ishga tushiriladi (har ~5 daqiqada). Qaytaradi: nechta xabar yuborilgani turlar bo'yicha."""
    sent = {"lesson": 0, "debt": 0, "goal": 0, "message": 0}
    if not tg.enabled(cfg) or sysset.get(conn, "reminders_enabled") != "1":
        return sent
    now = (now or datetime.now(TZ)).astimezone(TZ)
    today = now.date().isoformat()
    linked = {r["user_id"] for r in conn.execute("SELECT user_id FROM telegram_links WHERE reminders=1")}
    if not linked:
        return sent
    # 1) dars vaqti: boshlanishiga LESSON_LEAD_MIN daqiqa qolganda (oyna 10 daqiqa)
    for sch in conn.execute("SELECT s.group_id,s.start_time,s.note,g.name FROM group_schedule s JOIN groups g ON g.id=s.group_id "
                            "WHERE s.weekday=? AND g.status='active' AND g.deleted_at IS NULL", (now.weekday(),)):
        hh, mm = map(int, sch["start_time"].split(":"))
        start = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        mins = (start - now).total_seconds() / 60
        if not (LESSON_LEAD_MIN - 10 < mins <= LESSON_LEAD_MIN):
            continue
        txt = f"🚗 Bugun soat {sch['start_time']} da dars ({sch['name']})." + (f" {sch['note']}" if sch["note"] else "")
        for m in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (sch["group_id"],)):
            if m[0] in linked:
                sent["lesson"] += _send(conn, cfg, m[0], "lesson", f"{sch['group_id']}:{today}:{sch['start_time']}", txt)
    # 2) to'lov qoldig'i: haftada bir marta (dushanba kuni, 09:00 dan keyin)
    if now.weekday() == 0 and now.hour >= 9:
        wk = now.strftime("%G-W%V")
        for d in finance.debtors(conn, None, limit=None):
            sid = d.get("student_id")
            if sid in linked:
                sent["debt"] += _send(conn, cfg, sid, "debt", wk, f"💳 To'lov qoldig'i: {finance_fmt(d['balance_uzs'])}. Savollar bo'lsa ma'muriyatga murojaat qiling.")
    # 3) kunlik maqsad: kechqurun, bugun hech narsa yechmagan va eslatma yoqilgan o'quvchiga
    if now.hour >= GOAL_HOUR:
        for r in conn.execute("SELECT g.student_id,g.daily_target FROM student_learning_goals g JOIN users u ON u.id=g.student_id "
                              "WHERE g.reminder_enabled=1 AND u.status='active' AND NOT EXISTS (SELECT 1 FROM student_activity_daily a "
                              "WHERE a.student_id=g.student_id AND a.activity_date=? AND a.answered_count>0)", (today,)):
            if r["student_id"] in linked:
                sent["goal"] += _send(conn, cfg, r["student_id"], "goal", today, f"📚 Bugungi maqsad: {r['daily_target']} ta savol. Hali boshlamadingiz — 5 daqiqa yetadi!")
    # 4) ustoz / ma'muriyat xabarlari (so'nggi 24 soat)
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    for n in conn.execute("SELECT id,user_id,title,body FROM notifications WHERE kind IN ('message','announcement') AND created_at>=? ORDER BY id LIMIT 500", (since,)):
        if n["user_id"] in linked:
            sent["message"] += _send(conn, cfg, n["user_id"], "notif", str(n["id"]), f"✉️ {n['title']}\n{n['body'] or ''}")
    return sent


def finance_fmt(n: int) -> str:
    return f"{int(n):,}".replace(",", " ") + " so'm"
