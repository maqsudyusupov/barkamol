from datetime import date, timedelta

from app.services import finance, reports
from conftest import code_of


def _pay(w, amount, d=None, cid=None):
    cid = cid or w.e1["contract"]["id"]
    return finance.record_payment(w.db, w.f, cid, amount, received_date=d)["id"]


def test_overview_numbers_and_debtors(w):
    db, t = w.db, date.today().isoformat()
    pid = _pay(w, 500_000)
    finance.reverse_payment(db, w.f, pid, 100_000, "xato")
    finance.add_expense(db, w.f, w.branch, 50_000, "Ijara")
    o = finance.overview(db)
    assert o["today"]["income_uzs"] == 400_000            # to'lov - qaytarish
    assert o["today"]["expenses_uzs"] == 50_000
    assert o["month"]["income_uzs"] == 400_000 and o["year"]["income_uzs"] == 400_000
    assert o["debtors"] == 3 and o["debt_total_uzs"] == 3 * 2_000_000 - 400_000
    assert len(o["months"]) == 6 and o["months"][-1]["income_uzs"] == 400_000
    assert o["expense_categories"][0]["category"] == "Ijara"
    assert o["recent_payments"][0]["amount_uzs"] == 500_000
    assert finance.overview(db, w.branch2)["debtors"] == 0   # boshqa filialda hech narsa yo'q


def test_debtors_sorted_by_days_and_have_phone_field(w):
    old = (date.today() - timedelta(days=45)).isoformat()
    _pay(w, 100_000, d=old)
    d = finance.debtors(w.db)
    assert d[0]["days_since"] == 45 and d[0]["last_payment_date"] == old
    assert all("phone" in x for x in d)
    assert finance.overview(w.db)["overdue"] == 1


def test_payments_journal_filters_and_total(w):
    _pay(w, 300_000, d="2026-01-10")
    _pay(w, 200_000, d=date.today().isoformat())
    r = finance.payments_journal(w.db, date_from="2026-01-01", date_to="2026-01-31")
    assert r["total_uzs"] == 300_000 and len(r["items"]) == 1
    assert finance.payments_journal(w.db, q="valiyev")["total_uzs"] == 500_000
    assert finance.payments_journal(w.db, q="nobody")["items"] == []
    assert "300000" in reports.payments_csv(w.db)


def test_receipt(w):
    pid = _pay(w, 700_000)
    r = finance.receipt(w.db, pid)
    assert r["amount_uzs"] == 700_000 and r["balance_uzs"] == 1_300_000 and r["student"].startswith("Valiyev")
    assert code_of(finance.receipt, w.db, 9999) == "not_found"


def test_discount_rules(w):
    cid = w.e1["contract"]["id"]
    _pay(w, 1_500_000)
    assert finance.set_discount(w.db, w.f, cid, 300_000, "aksiya")["discount_uzs"] == 300_000
    assert finance.get_contract(w.db, cid)["balance_uzs"] == 200_000
    assert code_of(finance.set_discount, w.db, w.f, cid, 600_000, "x") == "discount_too_big"   # ortiqcha to'lov bo'lib qoladi
    assert code_of(finance.set_discount, w.db, w.f, cid, 3_000_000, "x") == "validation"
    assert code_of(finance.set_discount, w.db, w.f, cid, 100_000, " ") == "validation"


def test_delete_expense_keeps_audit(w):
    x = finance.add_expense(w.db, w.f, w.branch, 10_000, "Benzin")["id"]
    assert code_of(finance.delete_expense, w.db, w.f, x, "") == "validation"
    finance.delete_expense(w.db, w.f, x, "xato kiritildi")
    assert finance.list_expenses(w.db) == []
    assert w.db.execute("SELECT COUNT(*) FROM audit_logs WHERE action='expense.delete' AND entity_id=?", (x,)).fetchone()[0] == 1
    assert "Ijara" in finance.expense_categories(w.db)
