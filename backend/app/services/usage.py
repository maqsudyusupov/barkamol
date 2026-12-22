"""Foydalanish statistikasi: kim qachon faol bo'lgani, hozir onlayn kimlar, kunlik/haftalik/oylik hisobotlar.
Faollik yozuvi mavjud sessiya «ko'rildi» yangilanishiga ulangan (daqiqada bir marta), shuning uchun qo'shimcha yuk deyarli yo'q."""
from datetime import datetime, timedelta, timezone

from ..db import utcnow
from ..errors import ServiceError
from .common import TZ, today

ONLINE_MIN = 5          # oxirgi faollikdan shuncha daqiqa ichida — «onlayn»
ROLES = ("student", "teacher", "founder", "developer")


def online_cutoff(now: datetime | None = None) -> str:
    return ((now or datetime.now(timezone.utc)) - timedelta(minutes=ONLINE_MIN)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def record(conn, user_id: int, now: datetime, login: bool = False) -> None:
    """Tranzaksiya ichida yoki avtomatik commit rejimida chaqiriladi."""
    iso = now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    loc = now.astimezone(TZ)
    day, hour = loc.date().isoformat(), loc.hour
    conn.execute("INSERT INTO usage_daily(day,user_id,first_at,last_at,minutes,logins) VALUES (?,?,?,?,1,?) "
                 "ON CONFLICT(day,user_id) DO UPDATE SET last_at=excluded.last_at, minutes=minutes+1, logins=logins+excluded.logins",
                 (day, user_id, iso, iso, 1 if login else 0))
    conn.execute("INSERT OR IGNORE INTO usage_hours(day,hour,user_id) VALUES (?,?,?)", (day, hour, user_id))
    conn.execute("UPDATE users SET last_seen_at=? WHERE id=?", (iso, user_id))


def backfill(conn) -> None:
    """Eski bazalar uchun bir marta: sessiyalar tarixidan kunlik faollikni tiklaydi."""
    if conn.execute("SELECT 1 FROM usage_daily LIMIT 1").fetchone():
        return
    rows = conn.execute("SELECT user_id, created_at, last_seen_at FROM user_sessions").fetchall()
    if not rows:
        return
    acc: dict = {}
    for r in rows:
        try:
            a = datetime.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
            b = datetime.strptime(r["last_seen_at"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
        day = a.astimezone(TZ).date().isoformat()
        d = acc.setdefault((day, r["user_id"]), [r["created_at"], r["last_seen_at"], 0, 0])
        d[0], d[1] = min(d[0], r["created_at"]), max(d[1], r["last_seen_at"])
        d[2] += max(1, min(int((b - a).total_seconds() // 60), 600)); d[3] += 1
    conn.execute("BEGIN IMMEDIATE")
    try:
        for (day, uid), (f, l, m, n) in acc.items():
            conn.execute("INSERT OR IGNORE INTO usage_daily(day,user_id,first_at,last_at,minutes,logins) VALUES (?,?,?,?,?,?)", (day, uid, f, l, m, n))
        conn.execute("UPDATE users SET last_seen_at=(SELECT MAX(last_seen_at) FROM user_sessions s WHERE s.user_id=users.id) WHERE last_seen_at IS NULL")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK"); raise


def _name(r) -> str:
    n = " ".join(x for x in (r["first_name"], r["last_name"]) if x)
    return n or r["username"]


def online_users(conn, role: str | None = None, limit: int = 200) -> list[dict]:
    sql = ("SELECT u.id,u.username,u.role,MAX(s.last_seen_at) AS last_seen_at,"
           " COALESCE(st.first_name,t.first_name,u.first_name) AS first_name, COALESCE(st.last_name,t.last_name,u.last_name) AS last_name "
           "FROM user_sessions s JOIN users u ON u.id=s.user_id LEFT JOIN students st ON st.user_id=u.id LEFT JOIN teachers t ON t.user_id=u.id "
           "WHERE s.revoked_at IS NULL AND s.last_seen_at>?" + (" AND u.role=?" if role else "") + " GROUP BY u.id ORDER BY last_seen_at DESC LIMIT ?")
    args = [online_cutoff()] + ([role] if role else []) + [limit]
    return [{"id": r["id"], "username": r["username"], "role": r["role"], "name": _name(r), "last_seen_at": r["last_seen_at"]} for r in conn.execute(sql, args)]


def _role_clause(role: str | None) -> tuple[str, list]:
    if not role:
        return "", []
    if role == "staff":
        return " AND u.role IN ('founder','developer')", []
    if role not in ROLES:
        raise ServiceError(422, "validation", "Rol noto'g'ri.")
    return " AND u.role=?", [role]


def _period(conn, d1: str, d2: str, role: str | None) -> dict:
    rc, ra = _role_clause(role)
    r = conn.execute("SELECT COUNT(DISTINCT d.user_id) active, COALESCE(SUM(d.logins),0) visits, COALESCE(SUM(d.minutes),0) minutes "
                     "FROM usage_daily d JOIN users u ON u.id=d.user_id WHERE d.day BETWEEN ? AND ?" + rc, (d1, d2, *ra)).fetchone()
    by = {x["role"]: x["n"] for x in conn.execute(
        "SELECT u.role, COUNT(DISTINCT d.user_id) n FROM usage_daily d JOIN users u ON u.id=d.user_id WHERE d.day BETWEEN ? AND ?" + rc + " GROUP BY u.role", (d1, d2, *ra))}
    a = r["active"] or 0
    return {"from": d1, "to": d2, "active": a, "visits": r["visits"], "minutes": r["minutes"], "avg_minutes": round(r["minutes"] / a) if a else 0,
            "by_role": {k: by.get(k, 0) for k in ROLES}}


def _device(ua: str) -> str:
    u = (ua or "").lower()
    if "android" in u: return "Android"
    if "iphone" in u or "ipad" in u or "ios" in u: return "iPhone/iPad"
    if "windows" in u: return "Windows"
    if "mac os" in u or "macintosh" in u: return "Mac"
    if "linux" in u: return "Linux"
    return "Boshqa"


def report(conn, date_str: str | None = None, role: str | None = None) -> dict:
    t = today()
    day = date_str or t
    try:
        dd = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        raise ServiceError(422, "validation", "Sana YYYY-OO-KK ko'rinishida bo'lishi kerak.")
    if day > t:
        raise ServiceError(422, "validation", "Kelajak sanasi uchun statistika yo'q.")
    td = datetime.strptime(t, "%Y-%m-%d").date()
    rc, ra = _role_clause(role)
    iso = lambda d: d.isoformat()

    online = online_users(conn)
    if role:
        online = [o for o in online if (o["role"] in ("founder", "developer") if role == "staff" else o["role"] == role)]
    by_online = {k: sum(1 for o in online if o["role"] == k) for k in ROLES}
    totals = {r["role"]: r["n"] for r in conn.execute("SELECT role, COUNT(*) n FROM users WHERE status='active' GROUP BY role")}
    never = {r["role"]: r["n"] for r in conn.execute("SELECT role, COUNT(*) n FROM users WHERE status='active' AND last_seen_at IS NULL GROUP BY role")}

    periods = {"today": _period(conn, t, t, role), "yesterday": _period(conn, iso(td - timedelta(days=1)), iso(td - timedelta(days=1)), role),
               "week": _period(conn, iso(td - timedelta(days=6)), t, role), "month": _period(conn, iso(td - timedelta(days=29)), t, role)}

    # tanlangan kun
    sel = _period(conn, day, day, role)
    hourly = [0] * 24
    for r in conn.execute("SELECT h.hour, COUNT(*) n FROM usage_hours h JOIN users u ON u.id=h.user_id WHERE h.day=?" + rc + " GROUP BY h.hour", (day, *ra)):
        hourly[r["hour"]] = r["n"]
    top = [{"id": r["id"], "name": _name(r), "role": r["role"], "minutes": r["minutes"], "logins": r["logins"], "first_at": r["first_at"], "last_at": r["last_at"]} for r in conn.execute(
        "SELECT u.id,u.username,u.role,d.minutes,d.logins,d.first_at,d.last_at, COALESCE(st.first_name,t.first_name,u.first_name) AS first_name, COALESCE(st.last_name,t.last_name,u.last_name) AS last_name "
        "FROM usage_daily d JOIN users u ON u.id=d.user_id LEFT JOIN students st ON st.user_id=u.id LEFT JOIN teachers t ON t.user_id=u.id "
        "WHERE d.day=?" + rc + " ORDER BY d.minutes DESC, d.last_at DESC LIMIT 30", (day, *ra))]
    start_utc = datetime.combine(dd, datetime.min.time(), TZ).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    end_utc = datetime.combine(dd + timedelta(days=1), datetime.min.time(), TZ).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    devs: dict = {}
    for r in conn.execute("SELECT s.user_agent FROM user_sessions s JOIN users u ON u.id=s.user_id WHERE s.created_at>=? AND s.created_at<?" + rc, (start_utc, end_utc, *ra)):
        k = _device(r["user_agent"]); devs[k] = devs.get(k, 0) + 1
    new_users = conn.execute("SELECT COUNT(*) FROM users u WHERE substr(datetime(replace(substr(created_at,1,19),'T',' '),'+5 hours'),1,10)=?" + rc, (day, *ra)).fetchone()[0]
    selected = {**sel, "date": day, "hourly": hourly, "top": top, "devices": dict(sorted(devs.items(), key=lambda x: -x[1])), "new_users": new_users}

    # seriyalar
    rows = conn.execute("SELECT d.day, COUNT(DISTINCT d.user_id) active, SUM(d.logins) visits, SUM(d.minutes) minutes FROM usage_daily d JOIN users u ON u.id=d.user_id "
                        "WHERE d.day>=?" + rc + " GROUP BY d.day", (iso(td - timedelta(days=29)), *ra)).fetchall()
    m = {r["day"]: r for r in rows}
    daily = []
    for i in range(29, -1, -1):
        k = iso(td - timedelta(days=i)); r = m.get(k)
        daily.append({"day": k, "active": r["active"] if r else 0, "visits": (r["visits"] or 0) if r else 0, "minutes": (r["minutes"] or 0) if r else 0})
    mon = td - timedelta(days=td.weekday())
    weekly = []
    for i in range(11, -1, -1):
        a = mon - timedelta(weeks=i); b = min(a + timedelta(days=6), td)
        p = _period(conn, iso(a), iso(b), role); weekly.append({"start": iso(a), "end": iso(b), "active": p["active"], "visits": p["visits"], "minutes": p["minutes"]})
    monthly = []
    y, mo = td.year, td.month
    for i in range(11, -1, -1):
        yy, mm = y, mo - i
        while mm <= 0: mm += 12; yy -= 1
        a = datetime(yy, mm, 1).date(); b = (datetime(yy + (mm == 12), mm % 12 + 1, 1).date() - timedelta(days=1))
        b = min(b, td)
        p = _period(conn, iso(a), iso(b), role); monthly.append({"month": a.strftime("%Y-%m"), "active": p["active"], "visits": p["visits"], "minutes": p["minutes"]})

    return {"now": {"online": len(online), "by_role": by_online, "threshold_min": ONLINE_MIN}, "online": online[:100],
            "users": {"total": totals, "never_logged_in": never}, "periods": periods, "selected": selected,
            "daily": daily, "weekly": weekly, "monthly": monthly, "role": role or ""}


def presence_of(conn, user_id: int) -> dict:
    """Boshqa o'quvchiga ko'rinadigan holat: onlayn / oxirgi faollik. O'quvchi yashirgan bo'lsa hech narsa ko'rsatilmaydi."""
    r = conn.execute("SELECT u.last_seen_at, COALESCE(s.show_presence,0) AS show_online,"
                     " EXISTS(SELECT 1 FROM user_sessions x WHERE x.user_id=u.id AND x.revoked_at IS NULL AND x.last_seen_at>?) AS online "
                     "FROM users u LEFT JOIN students s ON s.user_id=u.id WHERE u.id=?", (online_cutoff(), user_id)).fetchone()
    if not r or not r["show_online"]:
        return {"online": False, "last_seen_at": None, "presence_hidden": True}
    return {"online": bool(r["online"]), "last_seen_at": r["last_seen_at"], "presence_hidden": False}
