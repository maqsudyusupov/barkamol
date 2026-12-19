"""O'quvchining test ishlashga sarflagan vaqti (ustozlar uchun «o'zi ustida ishlayapti» ko'rsatkichi).
Hisob: yakunlangan urinishlar (boshlanish → topshirish) + yakunlangan Battle'lar. Tab ochiq qoldirilib ketilgan urinish
natijani oshirib yubormasligi uchun har urinish savol soniga qarab cheklanadi (savoliga 2 daqiqadan ko'p emas).
Hammasi bitta SQL so'rovda guruh uchun hisoblanadi (har o'quvchi uchun alohida so'rov yo'q)."""
from datetime import datetime, timedelta, timezone

_PER_Q_CAP = 120   # soniya
_EMPTY = {"total_sec": 0, "week_sec": 0, "month_sec": 0, "attempts": 0, "battle_sec": 0, "active_days": 0}


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def many(conn, ids: list[int]) -> dict[int, dict]:
    out = {i: dict(_EMPTY) for i in ids}
    if not ids:
        return out
    now = datetime.now(timezone.utc)
    wk, mo = _iso(now - timedelta(days=7)), _iso(now - timedelta(days=30))
    marks = ",".join("?" * len(ids))
    dur = "MAX(0, MIN((julianday(submitted_at)-julianday(started_at))*86400, MAX(60, total*%d)))" % _PER_Q_CAP
    for r in conn.execute(
            f"SELECT student_id, COUNT(*) n, CAST(SUM({dur}) AS INTEGER) t, "
            f"CAST(SUM(CASE WHEN submitted_at>=? THEN {dur} ELSE 0 END) AS INTEGER) w, "
            f"CAST(SUM(CASE WHEN submitted_at>=? THEN {dur} ELSE 0 END) AS INTEGER) m, COUNT(DISTINCT substr(submitted_at,1,10)) d "
            f"FROM test_attempts WHERE status='scored' AND submitted_at IS NOT NULL AND student_id IN ({marks}) GROUP BY student_id", [wk, mo, *ids]):
        o = out[r["student_id"]]
        o.update(attempts=r["n"], total_sec=r["t"] or 0, week_sec=r["w"] or 0, month_sec=r["m"] or 0, active_days=r["d"])
    for r in conn.execute(
            f"SELECT student_id, CAST(SUM(total_ms)/1000 AS INTEGER) t, CAST(SUM(CASE WHEN finished_at>=? THEN total_ms ELSE 0 END)/1000 AS INTEGER) w, "
            f"CAST(SUM(CASE WHEN finished_at>=? THEN total_ms ELSE 0 END)/1000 AS INTEGER) m FROM battle_results WHERE student_id IN ({marks}) GROUP BY student_id", [wk, mo, *ids]):
        o = out[r["student_id"]]
        o["battle_sec"] = r["t"] or 0; o["total_sec"] += r["t"] or 0; o["week_sec"] += r["w"] or 0; o["month_sec"] += r["m"] or 0
    return out


def of(conn, student_id: int) -> dict:
    return many(conn, [student_id])[student_id]
