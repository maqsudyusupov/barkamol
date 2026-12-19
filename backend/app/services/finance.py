"""Moliya: shartnoma, to'lov, qarzdorlik, reversal, xarajat, hisobot.

Qoldiq = (shartnoma summasi - chegirma) - to'lovlar + qaytarilgan summalar  (spetsifikatsiya 10.3).
Barcha summalar butun UZS. To'lov o'chirilmaydi; xato reversal orqali tuzatiladi.
"""
import sqlite3
from datetime import date, timedelta

from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit
from .common import check_date, need, page, today

METHODS = ("cash", "bank_transfer", "other")

_BASE = """
WITH x AS (
  SELECT c.id, c.contract_number, c.enrollment_id, c.total_amount_uzs, c.discount_uzs, c.created_at,
         (c.total_amount_uzs - c.discount_uzs) AS payable_uzs,
         COALESCE((SELECT SUM(p.amount_uzs) FROM payments p WHERE p.contract_id=c.id),0) AS paid_uzs,
         COALESCE((SELECT SUM(r.amount_uzs) FROM payment_reversals r JOIN payments p ON p.id=r.payment_id
                   WHERE p.contract_id=c.id),0) AS reversed_uzs,
         e.student_id, e.branch_id, e.course_id,
         s.first_name, s.last_name, s.phone, b.name AS branch_name, co.name AS course_name
  FROM student_contracts c
  JOIN enrollments e ON e.id=c.enrollment_id
  JOIN students s ON s.user_id=e.student_id
  JOIN branches b ON b.id=e.branch_id
  JOIN courses co ON co.id=e.course_id
)
SELECT *, (payable_uzs - paid_uzs + reversed_uzs) AS balance_uzs FROM x
"""


def price_for(conn, course_id: int, branch_id: int, on_date: str) -> int | None:
    """Filialga xos narx ustun; bo'lmasa umumiy (branch_id NULL) narx."""
    row = conn.execute(
        "SELECT price_uzs FROM course_prices WHERE course_id=? AND branch_id=? AND valid_from<=? "
        "AND (valid_to IS NULL OR valid_to>=?) ORDER BY valid_from DESC, id DESC LIMIT 1",
        (course_id, branch_id, on_date, on_date)).fetchone()
    if row:
        return row[0]
    row = conn.execute(
        "SELECT price_uzs FROM course_prices WHERE course_id=? AND branch_id IS NULL AND valid_from<=? "
        "AND (valid_to IS NULL OR valid_to>=?) ORDER BY valid_from DESC, id DESC LIMIT 1",
        (course_id, on_date, on_date)).fetchone()
    return row[0] if row else None


def set_price(conn, actor_id: int, course_id: int, price_uzs: int, branch_id: int | None = None,
              valid_from: str | None = None) -> dict:
    """Narx o'zgarsa avvalgi shartnomalar o'zgarmaydi (summa shartnomada muzlatilgan)."""
    need(isinstance(price_uzs, int) and price_uzs >= 0, 422, "validation", "Narx butun UZS (0 dan katta yoki teng) bo'lishi kerak.")
    vf = check_date(valid_from or today(), "Narx boshlanish sanasi")
    with tx(conn):
        need(conn.execute("SELECT 1 FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)).fetchone(), 404, "not_found", "Kurs topilmadi.")
        if branch_id is not None:
            need(conn.execute("SELECT 1 FROM branches WHERE id=? AND deleted_at IS NULL", (branch_id,)).fetchone(), 404, "not_found", "Filial topilmadi.")
        prev_day = (date.fromisoformat(vf) - timedelta(days=1)).isoformat()
        conn.execute("UPDATE course_prices SET valid_to=? WHERE course_id=? AND valid_to IS NULL AND valid_from<? "
                     "AND ((branch_id IS NULL AND ? IS NULL) OR branch_id=?)",
                     (prev_day, course_id, vf, branch_id, branch_id))
        cur = conn.execute("INSERT INTO course_prices(course_id,branch_id,price_uzs,valid_from,created_at) VALUES (?,?,?,?,?)",
                           (course_id, branch_id, price_uzs, vf, utcnow()))
        audit.log(conn, actor_id, "course.price_change", "course", course_id,
                  after={"price_uzs": price_uzs, "branch_id": branch_id, "valid_from": vf})
    return {"id": cur.lastrowid}


def create_contract_in_tx(conn, actor_id: int, enrollment_id: int, discount_uzs: int = 0,
                          price_uzs: int | None = None) -> dict:
    """Tranzaksiya ichida chaqiriladi (enroll_student ham foydalanadi)."""
    e = conn.execute("SELECT * FROM enrollments WHERE id=?", (enrollment_id,)).fetchone()
    need(e, 404, "not_found", "Yozilish topilmadi.")
    need(not conn.execute("SELECT 1 FROM student_contracts WHERE enrollment_id=?", (enrollment_id,)).fetchone(),
         409, "conflict", "Bu yozilish uchun shartnoma allaqachon mavjud.")
    total = price_uzs if price_uzs is not None else price_for(conn, e["course_id"], e["branch_id"], e["start_date"])
    need(total is not None, 422, "price_missing",
         "Bu kurs/filial uchun narx belgilanmagan. Avval narx kiriting yoki summani qo'lda ko'rsating.")
    need(isinstance(total, int) and total >= 0, 422, "validation", "Narx butun UZS bo'lishi kerak.")
    need(isinstance(discount_uzs, int) and 0 <= discount_uzs <= total, 422, "validation",
         "Chegirma 0 dan shartnoma summasigacha bo'lishi kerak.")
    cur = conn.execute("INSERT INTO student_contracts(enrollment_id,total_amount_uzs,discount_uzs,created_at) VALUES (?,?,?,?)",
                       (enrollment_id, total, discount_uzs, utcnow()))
    number = f"BAM-{e['start_date'][:4]}-{cur.lastrowid:05d}"
    conn.execute("UPDATE student_contracts SET contract_number=? WHERE id=?", (number, cur.lastrowid))
    audit.log(conn, actor_id, "contract.create", "contract", cur.lastrowid,
              after={"number": number, "total": total, "discount": discount_uzs, "enrollment_id": enrollment_id})
    return {"id": cur.lastrowid, "contract_number": number, "total_amount_uzs": total, "discount_uzs": discount_uzs}


def create_contract(conn, actor_id, enrollment_id, discount_uzs=0, price_uzs=None) -> dict:
    with tx(conn):
        return create_contract_in_tx(conn, actor_id, enrollment_id, discount_uzs, price_uzs)


def get_contract(conn, contract_id: int) -> dict:
    r = conn.execute(_BASE + " WHERE id=?", (contract_id,)).fetchone()
    need(r, 404, "not_found", "Shartnoma topilmadi.")
    return dict(r)


def list_contracts(conn, branch_id=None, q=None, only_debt=False, limit=20, offset=0) -> list[dict]:
    if limit is None:           # ichki eksport uchun: cheklovsiz
        limit, offset = -1, 0
    else:
        limit, offset = page(limit, offset)
    where, args = [], []
    if branch_id:
        where.append("branch_id=?"); args.append(branch_id)
    if q:
        like = f"%{q.strip().lower()}%"
        where.append("(lower(first_name||' '||last_name) LIKE ? OR lower(contract_number) LIKE ?)"); args += [like, like]
    if only_debt:
        where.append("balance_uzs>0")
    sql = f"SELECT * FROM ({_BASE}) " + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ? OFFSET ?"
    return [dict(r) for r in conn.execute(sql, (*args, limit, offset))]


def record_payment(conn, actor_id: int, contract_id: int, amount_uzs: int, method: str = "cash",
                   received_date: str | None = None, receipt_no: str | None = None, note: str | None = None,
                   idempotency_key: str | None = None) -> dict:
    """Takroriy so'rov (bir xil idempotency_key) ikki marta hisoblanmaydi (SEC-pay)."""
    need(isinstance(amount_uzs, int) and amount_uzs > 0, 422, "validation", "Summa 0 dan katta butun UZS bo'lishi kerak.")
    need(method in METHODS, 422, "validation", "To'lov usuli noto'g'ri.")
    rd = check_date(received_date or today(), "To'lov sanasi")
    with tx(conn):
        if idempotency_key:
            ex = conn.execute("SELECT id FROM payments WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if ex:
                return {"id": ex[0], "duplicate": True}
        c = conn.execute(_BASE + " WHERE id=?", (contract_id,)).fetchone()
        need(c, 404, "not_found", "Shartnoma topilmadi.")
        need(amount_uzs <= c["balance_uzs"], 409, "overpayment",
             f"To'lov qoldiqdan oshib ketadi (qoldiq: {c['balance_uzs']} UZS).")
        cur = conn.execute(
            "INSERT INTO payments(contract_id,amount_uzs,method,received_date,received_by,receipt_no,note,idempotency_key,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (contract_id, amount_uzs, method, rd, actor_id, receipt_no, note, idempotency_key, utcnow()))
        audit.log(conn, actor_id, "payment.create", "payment", cur.lastrowid,
                  after={"contract_id": contract_id, "amount_uzs": amount_uzs, "method": method, "date": rd})
    return {"id": cur.lastrowid, "duplicate": False}


def list_payments(conn, contract_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT p.id,p.amount_uzs,p.method,p.received_date,p.receipt_no,p.note,"
        " COALESCE((SELECT SUM(amount_uzs) FROM payment_reversals r WHERE r.payment_id=p.id),0) AS reversed_uzs"
        " FROM payments p WHERE p.contract_id=? ORDER BY p.id", (contract_id,))]


def reverse_payment(conn, actor_id: int, payment_id: int, amount_uzs: int, reason: str) -> dict:
    need(isinstance(amount_uzs, int) and amount_uzs > 0, 422, "validation", "Summa 0 dan katta butun UZS bo'lishi kerak.")
    need((reason or "").strip(), 422, "validation", "Sabab ko'rsatilishi shart.")
    with tx(conn):
        p = conn.execute("SELECT * FROM payments WHERE id=?", (payment_id,)).fetchone()
        need(p, 404, "not_found", "To'lov topilmadi.")
        done = conn.execute("SELECT COALESCE(SUM(amount_uzs),0) FROM payment_reversals WHERE payment_id=?", (payment_id,)).fetchone()[0]
        need(amount_uzs <= p["amount_uzs"] - done, 409, "over_refund",
             f"Qaytariladigan summa to'lovdan oshib ketadi (qaytarish mumkin: {p['amount_uzs'] - done} UZS).")
        cur = conn.execute("INSERT INTO payment_reversals(payment_id,amount_uzs,reason,reversed_date,created_by,created_at)"
                           " VALUES (?,?,?,?,?,?)", (payment_id, amount_uzs, reason.strip(), today(), actor_id, utcnow()))
        audit.log(conn, actor_id, "payment.reverse", "payment", payment_id,
                  after={"reversal_id": cur.lastrowid, "amount_uzs": amount_uzs, "reason": reason.strip()})
    return {"id": cur.lastrowid}


def add_expense(conn, actor_id: int, branch_id: int, amount_uzs: int, category: str,
                expense_date: str | None = None, note: str | None = None) -> dict:
    need(isinstance(amount_uzs, int) and amount_uzs > 0, 422, "validation", "Summa 0 dan katta butun UZS bo'lishi kerak.")
    need((category or "").strip(), 422, "validation", "Xarajat toifasi kiritilmagan.")
    d = check_date(expense_date or today(), "Xarajat sanasi")
    with tx(conn):
        need(conn.execute("SELECT 1 FROM branches WHERE id=? AND deleted_at IS NULL", (branch_id,)).fetchone(), 404, "not_found", "Filial topilmadi.")
        cur = conn.execute("INSERT INTO expenses(branch_id,amount_uzs,category,expense_date,note,created_by,created_at)"
                           " VALUES (?,?,?,?,?,?,?)", (branch_id, amount_uzs, category.strip(), d, note, actor_id, utcnow()))
        audit.log(conn, actor_id, "expense.create", "expense", cur.lastrowid,
                  after={"branch_id": branch_id, "amount_uzs": amount_uzs, "category": category.strip()})
    return {"id": cur.lastrowid}


def list_expenses(conn, branch_id=None, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    sql = ("SELECT x.id,x.branch_id,b.name AS branch_name,x.amount_uzs,x.category,x.expense_date,x.note "
           "FROM expenses x JOIN branches b ON b.id=x.branch_id")
    args: list = []
    if branch_id:
        sql += " WHERE x.branch_id=?"; args.append(branch_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY x.id DESC LIMIT ? OFFSET ?", (*args, limit, offset))]


def report(conn, branch_id: int | None = None, date_from: str | None = None, date_to: str | None = None) -> dict:
    """Tushum / qaytarish / xarajat / qarzdorlik. Boshqaruvchi umumiy va filial kesimini ko'radi."""
    df = check_date(date_from, "Boshlanish sanasi") if date_from else "0000-01-01"
    dt = check_date(date_to, "Tugash sanasi") if date_to else "9999-12-31"
    bsql, bargs = (" AND e.branch_id=?", [branch_id]) if branch_id else ("", [])

    def income(a, b):
        return conn.execute(
            "SELECT COALESCE(SUM(p.amount_uzs),0) FROM payments p JOIN student_contracts c ON c.id=p.contract_id "
            "JOIN enrollments e ON e.id=c.enrollment_id WHERE p.received_date BETWEEN ? AND ?" + bsql, (a, b, *bargs)).fetchone()[0]

    def refunds(a, b):
        return conn.execute(
            "SELECT COALESCE(SUM(r.amount_uzs),0) FROM payment_reversals r JOIN payments p ON p.id=r.payment_id "
            "JOIN student_contracts c ON c.id=p.contract_id JOIN enrollments e ON e.id=c.enrollment_id "
            "WHERE r.reversed_date BETWEEN ? AND ?" + bsql, (a, b, *bargs)).fetchone()[0]

    def expenses(a, b):
        return conn.execute(
            "SELECT COALESCE(SUM(amount_uzs),0) FROM expenses e WHERE expense_date BETWEEN ? AND ?" + bsql,
            (a, b, *bargs)).fetchone()[0]

    t = today()
    month_start = t[:8] + "01"
    contracts = [dict(r) for r in conn.execute(
        f"SELECT * FROM ({_BASE}) " + ("WHERE branch_id=?" if branch_id else ""), bargs)]
    full = sum(1 for c in contracts if c["balance_uzs"] <= 0)
    none = sum(1 for c in contracts if c["balance_uzs"] > 0 and c["paid_uzs"] - c["reversed_uzs"] <= 0)
    inc, ref, exp = income(df, dt), refunds(df, dt), expenses(df, dt)
    by_branch = []
    for b in conn.execute("SELECT id,name FROM branches WHERE deleted_at IS NULL ORDER BY id"):
        if branch_id and b["id"] != branch_id:
            continue
        i = conn.execute("SELECT COALESCE(SUM(p.amount_uzs),0) FROM payments p JOIN student_contracts c ON c.id=p.contract_id "
                         "JOIN enrollments e ON e.id=c.enrollment_id WHERE e.branch_id=? AND p.received_date BETWEEN ? AND ?",
                         (b["id"], df, dt)).fetchone()[0]
        r = conn.execute("SELECT COALESCE(SUM(r.amount_uzs),0) FROM payment_reversals r JOIN payments p ON p.id=r.payment_id "
                         "JOIN student_contracts c ON c.id=p.contract_id JOIN enrollments e ON e.id=c.enrollment_id "
                         "WHERE e.branch_id=? AND r.reversed_date BETWEEN ? AND ?", (b["id"], df, dt)).fetchone()[0]
        x = conn.execute("SELECT COALESCE(SUM(amount_uzs),0) FROM expenses WHERE branch_id=? AND expense_date BETWEEN ? AND ?",
                         (b["id"], df, dt)).fetchone()[0]
        by_branch.append({"branch_id": b["id"], "branch": b["name"], "income_uzs": i, "refunds_uzs": r,
                          "expenses_uzs": x, "net_uzs": i - r - x})
    return {
        "income_uzs": inc, "refunds_uzs": ref, "expenses_uzs": exp, "net_uzs": inc - ref - exp,
        "today_income_uzs": income(t, t), "month_income_uzs": income(month_start, t),
        "debt_total_uzs": sum(c["balance_uzs"] for c in contracts if c["balance_uzs"] > 0),
        "contracts": len(contracts), "fully_paid": full, "not_paid": none,
        "partially_paid": len(contracts) - full - none, "by_branch": by_branch,
    }


def student_finance(conn, student_id: int) -> list[dict]:
    """Student faqat o'z shartnomalari va to'lovlarini ko'radi."""
    out = []
    for c in conn.execute(f"SELECT * FROM ({_BASE}) WHERE student_id=? ORDER BY id", (student_id,)):
        d = dict(c)
        d["payments"] = list_payments(conn, c["id"])
        out.append(d)
    return out


# ---------- Boshqaruvchi uchun sodda ko'rinish (v1.0.0-rc9)
def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def debtors(conn, branch_id: int | None = None, limit: int | None = 50) -> list[dict]:
    """Qarzdorlar: eng katta/eng eski qarz birinchi. last_payment va kun hisobi bilan."""
    out = []
    for c in list_contracts(conn, branch_id=branch_id, only_debt=True, limit=None):
        last = conn.execute("SELECT MAX(received_date) FROM payments WHERE contract_id=?", (c["id"],)).fetchone()[0]
        since = last or c["created_at"][:10]
        c["last_payment_date"] = last
        c["days_since"] = max(0, _days(since, today()))
        out.append(c)
    out.sort(key=lambda c: (-c["days_since"], -c["balance_uzs"]))
    return out if limit is None else out[:limit]


def overview(conn, branch_id: int | None = None) -> dict:
    """Bosh sahifa: bugun / hafta / oy / yil, qarzdorlar, oxirgi 6 oy, xarajat toifalari, so'nggi harakatlar."""
    t = today()
    td = date.fromisoformat(t)
    week_start = (td - timedelta(days=td.weekday())).isoformat()
    month_start, year_start = t[:8] + "01", t[:5] + "01-01"
    bj = " AND e.branch_id=?" if branch_id else ""
    ba = [branch_id] if branch_id else []

    def inc(a, b):
        return conn.execute("SELECT COALESCE(SUM(p.amount_uzs),0) FROM payments p JOIN student_contracts c ON c.id=p.contract_id "
                            "JOIN enrollments e ON e.id=c.enrollment_id WHERE p.received_date BETWEEN ? AND ?" + bj, (a, b, *ba)).fetchone()[0]

    def ref(a, b):
        return conn.execute("SELECT COALESCE(SUM(r.amount_uzs),0) FROM payment_reversals r JOIN payments p ON p.id=r.payment_id "
                            "JOIN student_contracts c ON c.id=p.contract_id JOIN enrollments e ON e.id=c.enrollment_id "
                            "WHERE r.reversed_date BETWEEN ? AND ?" + bj, (a, b, *ba)).fetchone()[0]

    def exp(a, b):
        return conn.execute("SELECT COALESCE(SUM(amount_uzs),0) FROM expenses e WHERE expense_date BETWEEN ? AND ?" + bj, (a, b, *ba)).fetchone()[0]

    def clean(a, b):          # sof tushum = to'lovlar - qaytarilganlar
        return inc(a, b) - ref(a, b)

    months = []
    y, m = td.year, td.month
    for _ in range(6):
        a = f"{y:04d}-{m:02d}-01"
        b = f"{y:04d}-{m:02d}-31"
        months.append({"month": f"{y:04d}-{m:02d}", "income_uzs": clean(a, b), "expenses_uzs": exp(a, b)})
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()
    cats = [dict(r) for r in conn.execute(
        "SELECT category, SUM(amount_uzs) AS amount_uzs FROM expenses e WHERE expense_date BETWEEN ? AND ?" + bj +
        " GROUP BY category ORDER BY amount_uzs DESC LIMIT 8", (month_start, t, *ba))]
    ds = debtors(conn, branch_id, limit=None)
    over = [d for d in ds if d["days_since"] >= 30]
    recent = [dict(r) for r in conn.execute(
        "SELECT p.id,p.amount_uzs,p.method,p.received_date,p.receipt_no,s.first_name,s.last_name FROM payments p "
        "JOIN student_contracts c ON c.id=p.contract_id JOIN enrollments e ON e.id=c.enrollment_id "
        "JOIN students s ON s.user_id=e.student_id WHERE 1=1" + bj + " ORDER BY p.id DESC LIMIT 8", ba)]
    return {
        "today": {"income_uzs": clean(t, t), "expenses_uzs": exp(t, t)},
        "week": {"income_uzs": clean(week_start, t), "expenses_uzs": exp(week_start, t)},
        "month": {"income_uzs": clean(month_start, t), "expenses_uzs": exp(month_start, t)},
        "year": {"income_uzs": clean(year_start, t), "expenses_uzs": exp(year_start, t)},
        "debt_total_uzs": sum(d["balance_uzs"] for d in ds), "debtors": len(ds),
        "overdue": len(over), "overdue_uzs": sum(d["balance_uzs"] for d in over),
        "top_debtors": ds[:6], "months": months, "expense_categories": cats, "recent_payments": recent,
    }


def payments_journal(conn, branch_id=None, date_from=None, date_to=None, q=None, limit=30, offset=0) -> dict:
    df = check_date(date_from, "Boshlanish sanasi") if date_from else "0000-01-01"
    dt = check_date(date_to, "Tugash sanasi") if date_to else "9999-12-31"
    where, args = ["p.received_date BETWEEN ? AND ?"], [df, dt]
    if branch_id:
        where.append("e.branch_id=?"); args.append(branch_id)
    if q:
        where.append("(lower(s.first_name||' '||s.last_name) LIKE ? OR lower(c.contract_number) LIKE ?)")
        args += [f"%{q.strip().lower()}%"] * 2
    base = ("FROM payments p JOIN student_contracts c ON c.id=p.contract_id JOIN enrollments e ON e.id=c.enrollment_id "
            "JOIN students s ON s.user_id=e.student_id JOIN branches b ON b.id=e.branch_id WHERE " + " AND ".join(where))
    total = conn.execute("SELECT COALESCE(SUM(p.amount_uzs),0) " + base, args).fetchone()[0]
    if limit is None:
        limit, offset = -1, 0
    else:
        limit, offset = page(limit, offset)
    rows = [dict(r) for r in conn.execute(
        "SELECT p.id,p.amount_uzs,p.method,p.received_date,p.receipt_no,p.note,c.contract_number,s.first_name,s.last_name,"
        "b.name AS branch_name,COALESCE((SELECT SUM(amount_uzs) FROM payment_reversals r WHERE r.payment_id=p.id),0) AS reversed_uzs "
        + base + " ORDER BY p.received_date DESC, p.id DESC LIMIT ? OFFSET ?", (*args, limit, offset))]
    return {"items": rows, "total_uzs": total}


def receipt(conn, payment_id: int) -> dict:
    r = conn.execute(
        "SELECT p.id,p.amount_uzs,p.method,p.received_date,p.receipt_no,p.note,c.id AS contract_id,c.contract_number "
        "FROM payments p JOIN student_contracts c ON c.id=p.contract_id WHERE p.id=?", (payment_id,)).fetchone()
    need(r, 404, "not_found", "To'lov topilmadi.")
    d = dict(r)
    c = get_contract(conn, d["contract_id"])
    d.update({"student": f"{c['last_name']} {c['first_name']}", "course_name": c["course_name"], "branch_name": c["branch_name"],
              "payable_uzs": c["payable_uzs"], "balance_uzs": c["balance_uzs"],
              "paid_total_uzs": c["paid_uzs"] - c["reversed_uzs"]})
    return d


def set_discount(conn, actor_id: int, contract_id: int, discount_uzs: int, reason: str) -> dict:
    need(isinstance(discount_uzs, int) and discount_uzs >= 0, 422, "validation", "Chegirma 0 dan katta yoki teng butun son bo'lishi kerak.")
    need((reason or "").strip(), 422, "validation", "Sabab ko'rsatilishi shart.")
    with tx(conn):
        c = conn.execute(_BASE + " WHERE id=?", (contract_id,)).fetchone()
        need(c, 404, "not_found", "Shartnoma topilmadi.")
        need(discount_uzs <= c["total_amount_uzs"], 422, "validation", "Chegirma shartnoma summasidan oshmasligi kerak.")
        net_paid = c["paid_uzs"] - c["reversed_uzs"]
        need(c["total_amount_uzs"] - discount_uzs >= net_paid, 409, "discount_too_big",
             f"Bu chegirma bilan o'quvchi ortiqcha to'lagan bo'lib qoladi (to'langan: {net_paid} UZS). Avval to'lovni qaytaring.")
        conn.execute("UPDATE student_contracts SET discount_uzs=? WHERE id=?", (discount_uzs, contract_id))
        audit.log(conn, actor_id, "contract.discount", "contract", contract_id,
                  before={"discount_uzs": c["discount_uzs"]}, after={"discount_uzs": discount_uzs, "reason": reason.strip()})
    return {"id": contract_id, "discount_uzs": discount_uzs}


def delete_expense(conn, actor_id: int, expense_id: int, reason: str) -> dict:
    """Xato kiritilgan xarajatni olib tashlash. Ma'lumot audit jurnalida saqlanadi."""
    need((reason or "").strip(), 422, "validation", "Sabab ko'rsatilishi shart.")
    with tx(conn):
        x = conn.execute("SELECT * FROM expenses WHERE id=?", (expense_id,)).fetchone()
        need(x, 404, "not_found", "Xarajat topilmadi.")
        conn.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
        audit.log(conn, actor_id, "expense.delete", "expense", expense_id,
                  before={k: x[k] for k in ("branch_id", "amount_uzs", "category", "expense_date", "note")},
                  after={"reason": reason.strip()})
    return {"ok": True}


def expense_categories(conn) -> list[str]:
    base = ["Ijara", "Oylik maosh", "Yoqilg'i", "Avtomobil ta'miri", "Kommunal to'lovlar", "Soliq", "Reklama", "Jihozlar", "Boshqa"]
    used = [r[0] for r in conn.execute("SELECT category FROM expenses GROUP BY category ORDER BY COUNT(*) DESC LIMIT 15")]
    return list(dict.fromkeys(used + base))
