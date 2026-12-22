"""Boshqaruvchi boshqaruv paneli va CSV eksport."""
import csv
import io

from . import finance, usage
from .common import today


_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v):
    """T-04: matn Excel/Sheets'da formula sifatida bajarilmasligi uchun xavfli belgilar bilan boshlansa, oldiga apostrof qo'yiladi
    (sonlar tegmaydi; foydalanuvchi kiritgan ism, izoh va h.k. ana shunday)."""
    return "'" + v if isinstance(v, str) and v.startswith(_FORMULA) else v


class _SafeWriter:
    def __init__(self, buf):
        self._w = csv.writer(buf)

    def writerow(self, row):
        self._w.writerow([safe_cell(x) for x in row])


def _csv_writer(buf):
    return _SafeWriter(buf)


def dashboard(conn) -> dict:
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    t = today()
    return {
        "students": one("SELECT COUNT(*) FROM users WHERE role='student' AND status='active'"),
        "teachers": one("SELECT COUNT(*) FROM users WHERE role='teacher' AND status='active'"),
        "groups": one("SELECT COUNT(*) FROM groups WHERE status='active'"),
        "branches": one("SELECT COUNT(*) FROM branches WHERE status='active'"),
        "published_questions": one("SELECT COUNT(*) FROM questions WHERE status='published'"),
        "pending_review": one("SELECT (SELECT COUNT(*) FROM questions WHERE status='pending') + "
                              "(SELECT COUNT(*) FROM test_collections WHERE status='pending') + (SELECT COUNT(*) FROM lessons WHERE status='pending') + (SELECT COUNT(*) FROM materials WHERE status='pending')"),
        "attempts_today": one("SELECT COUNT(*) FROM test_attempts WHERE substr(started_at,1,10)=?", t),
        "active_sessions": one("SELECT COUNT(*) FROM user_sessions WHERE revoked_at IS NULL"),
        "online_now": one("SELECT COUNT(DISTINCT user_id) FROM user_sessions WHERE revoked_at IS NULL AND last_seen_at>?", usage.online_cutoff()),
        "active_today": one("SELECT COUNT(*) FROM usage_daily WHERE day=?", t),
        "finance": finance.report(conn),
    }


def debtors_csv(conn, branch_id: int | None = None) -> str:
    buf = io.StringIO()
    w = _csv_writer(buf)
    w.writerow(["Shartnoma", "Ism", "Familiya", "Filial", "Kurs", "Summa (UZS)", "Chegirma", "To'langan", "Qaytarilgan", "Qoldiq"])
    for c in finance.list_contracts(conn, branch_id=branch_id, only_debt=True, limit=None):
        w.writerow([c["contract_number"], c["first_name"], c["last_name"], c["branch_name"], c["course_name"],
                    c["total_amount_uzs"], c["discount_uzs"], c["paid_uzs"], c["reversed_uzs"], c["balance_uzs"]])
    return buf.getvalue()


def payments_csv(conn, branch_id=None, date_from=None, date_to=None) -> str:
    buf = io.StringIO()
    w = _csv_writer(buf)
    w.writerow(["Sana", "Shartnoma", "Ism", "Familiya", "Filial", "Summa (UZS)", "Usul", "Chek", "Qaytarilgan", "Izoh"])
    for p in finance.payments_journal(conn, branch_id, date_from, date_to, limit=None)["items"]:
        w.writerow([p["received_date"], p["contract_number"], p["first_name"], p["last_name"], p["branch_name"],
                    p["amount_uzs"], p["method"], p["receipt_no"] or "", p["reversed_uzs"], p["note"] or ""])
    return buf.getvalue()


def expenses_csv(conn, branch_id=None) -> str:
    buf = io.StringIO()
    w = _csv_writer(buf)
    w.writerow(["Sana", "Filial", "Toifa", "Summa (UZS)", "Izoh"])
    sql = "SELECT x.expense_date,b.name,x.category,x.amount_uzs,x.note FROM expenses x JOIN branches b ON b.id=x.branch_id"
    args = []
    if branch_id:
        sql += " WHERE x.branch_id=?"; args.append(branch_id)
    for r in conn.execute(sql + " ORDER BY x.expense_date DESC, x.id DESC", args):
        w.writerow([r[0], r[1], r[2], r[3], r[4] or ""])
    return buf.getvalue()


def audit_csv(conn, limit: int = 5000, **flt) -> str:
    from .founder import _audit_where
    buf = io.StringIO()
    w = _csv_writer(buf)
    w.writerow(["id", "vaqt (UTC)", "foydalanuvchi", "amal", "obyekt", "obyekt id", "oldin", "keyin"])
    wh, a = _audit_where(p="l.", **flt)
    for r in conn.execute("SELECT l.id,l.created_at,COALESCE(u.username,'tizim') actor,l.action,l.entity_type,l.entity_id,l.before_data,l.after_data "
                          "FROM audit_logs l LEFT JOIN users u ON u.id=l.actor_id" + wh + " ORDER BY l.id DESC LIMIT ?", (*a, max(1, min(limit, 20000)))):
        w.writerow(list(r))
    return buf.getvalue()
