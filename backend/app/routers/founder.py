from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from ..config import Settings
from ..deps import developer_only, founder_only, get_conn, settings
from ..services import (auth, finance, founder as svc, insights, notify, ops, qreports, reminders, reports, settings as sysset, structure, teacher, usage)

router = APIRouter(prefix="/api/v1/founder", tags=["founder"])


# ---------- modellar
class BranchIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str | None = None
    phone: str | None = None


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(max_length=256)
    role: str
    first_name: str = ""
    last_name: str = ""
    phone: str | None = None
    birth_date: str | None = None          # YYYY-MM-DD (student va ustoz uchun majburiy)
    course_start_date: str | None = None   # YYYY-MM-DD (faqat student uchun majburiy)


class ProfileUpdateIn(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    birth_date: str | None = None
    course_start_date: str | None = None


class StatusIn(BaseModel):
    status: str


class ExamProfileIn(BaseModel):
    name: str
    category: str
    question_count: int = Field(gt=0)
    duration_seconds: int = Field(gt=0)
    pass_threshold: int = Field(ge=0)
    allowed_errors: int | None = None
    mode: str = "exam"
    feedback_policy: str = "after_submit"
    selection_rules: dict | None = None
    description: str = ""


class PublishIn(BaseModel):
    source_note: str = ""


class ExamStatusIn(BaseModel):
    action: str


class ExamProfileUpdate(BaseModel):
    name: str
    category: str = "B"
    question_count: int = Field(gt=0)
    duration_seconds: int = Field(gt=0)
    pass_threshold: int = Field(ge=0)
    mode: str = "exam"
    selection_rules: dict | None = None
    description: str = ""


class CourseIn(BaseModel):
    name: str
    category: str
    duration_days: int


class PriceIn(BaseModel):
    price_uzs: int
    branch_id: int | None = None
    valid_from: str | None = None


class GroupIn(BaseModel):
    branch_id: int
    name: str
    course_id: int | None = None


class TeacherAssignIn(BaseModel):
    teacher_id: int


class EnrollIn(BaseModel):
    student_id: int
    course_id: int
    branch_id: int
    group_id: int | None = None
    start_date: str | None = None
    discount_uzs: int = 0
    price_uzs: int | None = None


class MoveIn(BaseModel):
    group_id: int | None = None
    branch_id: int | None = None
    media_ids: list[int] | None = None


class PaymentIn(BaseModel):
    contract_id: int
    amount_uzs: int
    method: str = "cash"
    received_date: str | None = None
    receipt_no: str | None = None
    note: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=80)


class ReverseIn(BaseModel):
    amount_uzs: int
    reason: str


class DiscountIn(BaseModel):
    discount_uzs: int
    reason: str


class ReasonIn(BaseModel):
    reason: str


class ExpenseIn(BaseModel):
    branch_id: int
    amount_uzs: int
    category: str
    expense_date: str | None = None
    note: str | None = None


class SettingIn(BaseModel):
    value: str


class AnnounceIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)
    branch_id: int | None = None
    media_ids: list[int] | None = None


class AttRecord(BaseModel):
    student_id: int
    status: str
    note: str | None = None


class AttendanceIn(BaseModel):
    group_id: int
    lesson_date: str
    records: list[AttRecord]


# ---------- boshqaruv paneli
@router.get("/leaderboard")
def leaderboard(scope: str = Query("all"), period: str = Query("week"), group_id: int | None = None, branch_id: int | None = None,
                user=Depends(founder_only), conn=Depends(get_conn)):
    from ..services import points
    return points.leaderboard_for_staff(conn, scope, period, group_id, branch_id)


@router.get("/usage")
def usage_report(date: str | None = None, role: str | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return usage.report(conn, date or None, role or None)


@router.get("/usage/online")
def usage_online(role: str | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": usage.online_users(conn, role or None), "threshold_min": usage.ONLINE_MIN}


@router.get("/dashboard")
def dashboard(user=Depends(founder_only), conn=Depends(get_conn)):
    return reports.dashboard(conn)


@router.get("/system/health")
def health(user=Depends(founder_only), conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    conn.execute("SELECT 1").fetchone()
    return ops.health_report(conn, cfg)


@router.get("/system/errors")
def system_errors(limit: int = Query(100, ge=1, le=500), kind: str | None = None, q: str | None = None,
                  user=Depends(developer_only), conn=Depends(get_conn)):
    return {"items": ops.recent_errors(conn, limit, kind, q)}


# ---------- filial / foydalanuvchi
@router.get("/branches")
def branches(user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": svc.list_branches(conn)}


@router.post("/branches", status_code=201)
def create_branch(body: BranchIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.create_branch(conn, user["id"], body.name, body.address, body.phone)


@router.get("/users")
def users(role: str | None = None, q: str | None = None, status: str | None = None, limit: int = Query(20, ge=1, le=50),
          offset: int = Query(0, ge=0), user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": svc.list_users(conn, role, limit, offset, q, user["real_role"], status)}


@router.post("/users", status_code=201)
def create_user(body: UserIn, user=Depends(founder_only), conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    return svc.create_user(conn, cfg, user["id"], actor_role=user["real_role"], **body.model_dump())


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: ProfileUpdateIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.update_profile(conn, user["id"], user_id, **body.model_dump())


@router.patch("/users/{user_id}/status")
def set_status(user_id: int, body: StatusIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.set_user_status(conn, user["id"], user_id, body.status, user["real_role"])


@router.post("/users/{user_id}/force-logout")
def force_logout(user_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"revoked": auth.force_logout(conn, user["id"], user_id, user["real_role"])}


# ---------- kurs / guruh / yozilish
@router.get("/courses")
def courses(user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": structure.list_courses(conn)}


@router.post("/courses", status_code=201)
def create_course(body: CourseIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return structure.create_course(conn, user["id"], body.name, body.category, body.duration_days)


@router.post("/courses/{course_id}/price", status_code=201)
def set_price(course_id: int, body: PriceIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.set_price(conn, user["id"], course_id, body.price_uzs, body.branch_id, body.valid_from)


@router.get("/groups")
def groups(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": structure.list_groups(conn, branch_id)}


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return structure.create_group(conn, user["id"], body.branch_id, body.name, body.course_id)


@router.post("/groups/{group_id}/teachers", status_code=201)
def assign_teacher(group_id: int, body: TeacherAssignIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return structure.assign_teacher(conn, user["id"], group_id, body.teacher_id)


@router.delete("/groups/{group_id}/teachers/{teacher_id}")
def unassign_teacher(group_id: int, teacher_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return structure.unassign_teacher(conn, user["id"], group_id, teacher_id)


@router.get("/enrollments")
def enrollments(student_id: int | None = None, group_id: int | None = None,
                user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": structure.list_enrollments(conn, student_id, group_id)}


@router.post("/enrollments", status_code=201)
def enroll(body: EnrollIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return structure.enroll_student(conn, user["id"], **body.model_dump())


@router.post("/students/{student_id}/move")
def move_student(student_id: int, body: MoveIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return structure.move_student(conn, user["id"], student_id, body.group_id, body.branch_id)


# ---------- moliya
@router.get("/finance/contracts")
def contracts(branch_id: int | None = None, q: str | None = None, only_debt: bool = False,
              limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
              user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": finance.list_contracts(conn, branch_id, q, only_debt, limit, offset)}


@router.get("/finance/contracts/{contract_id}")
def contract(contract_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    c = finance.get_contract(conn, contract_id)
    c["payments"] = finance.list_payments(conn, contract_id)
    return c


@router.post("/finance/payments", status_code=201)
def pay(body: PaymentIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.record_payment(conn, user["id"], **body.model_dump())


@router.post("/finance/payments/{payment_id}/reverse", status_code=201)
def reverse(payment_id: int, body: ReverseIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.reverse_payment(conn, user["id"], payment_id, body.amount_uzs, body.reason)


@router.get("/finance/expenses")
def expenses(branch_id: int | None = None, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
             user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": finance.list_expenses(conn, branch_id, limit, offset)}


@router.post("/finance/expenses", status_code=201)
def add_expense(body: ExpenseIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.add_expense(conn, user["id"], **body.model_dump())


@router.get("/finance/report")
def finance_report(branch_id: int | None = None, date_from: str | None = None, date_to: str | None = None,
                   user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.report(conn, branch_id, date_from, date_to)


@router.get("/finance/debtors.csv")
def debtors_csv(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    body = "﻿" + reports.debtors_csv(conn, branch_id)   # BOM: Excel o'zbekcha harflarni to'g'ri ochadi
    return Response(content=body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="qarzdorlar.csv"'})


@router.get("/finance/overview")
def finance_overview(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.overview(conn, branch_id)


@router.get("/finance/debtors")
def finance_debtors(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": finance.debtors(conn, branch_id, limit=None)}


@router.get("/finance/payments")
def finance_payments(branch_id: int | None = None, date_from: str | None = None, date_to: str | None = None,
                     q: str | None = None, limit: int = 30, offset: int = 0,
                     user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.payments_journal(conn, branch_id, date_from, date_to, q, limit, offset)


@router.get("/finance/payments.csv")
def payments_csv(branch_id: int | None = None, date_from: str | None = None, date_to: str | None = None,
                 user=Depends(founder_only), conn=Depends(get_conn)):
    body = "\ufeff" + reports.payments_csv(conn, branch_id, date_from, date_to)
    return Response(content=body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="tolovlar.csv"'})


@router.get("/finance/expenses.csv")
def expenses_csv(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    body = "\ufeff" + reports.expenses_csv(conn, branch_id)
    return Response(content=body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="xarajatlar.csv"'})


@router.get("/finance/payments/{payment_id}/receipt")
def payment_receipt(payment_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.receipt(conn, payment_id)


@router.post("/finance/contracts/{contract_id}/discount")
def contract_discount(contract_id: int, body: DiscountIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.set_discount(conn, user["id"], contract_id, body.discount_uzs, body.reason)


@router.post("/finance/expenses/{expense_id}/delete")
def expense_delete(expense_id: int, body: ReasonIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return finance.delete_expense(conn, user["id"], expense_id, body.reason)


@router.get("/finance/expense-categories")
def expense_cats(user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": finance.expense_categories(conn)}


# ---------- imtihon profillari
@router.get("/exam-profiles")
def exam_profiles(user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": svc.list_exam_profiles(conn)}


@router.post("/exam-profiles", status_code=201)
def create_profile(body: ExamProfileIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.create_exam_profile(conn, user["id"], **body.model_dump())


@router.put("/exam-profiles/{profile_id}")
def exam_profile_update(profile_id: int, body: ExamProfileUpdate, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.update_exam_profile(conn, user["id"], profile_id, **body.model_dump())


@router.post("/exam-profiles/{profile_id}/status")
def exam_profile_status(profile_id: int, body: ExamStatusIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.set_exam_profile_status(conn, user["id"], profile_id, body.action)


@router.post("/exam-profiles/{profile_id}/duplicate", status_code=201)
def exam_profile_duplicate(profile_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.duplicate_exam_profile(conn, user["id"], profile_id)


@router.delete("/exam-profiles/{profile_id}")
def exam_profile_delete(profile_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.delete_exam_profile(conn, user["id"], profile_id)


@router.get("/exam-profiles/{profile_id}/check")
def exam_profile_check(profile_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.check_exam_profile(conn, profile_id)


@router.post("/exam-profiles/{profile_id}/publish")
def publish_profile(profile_id: int, body: PublishIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return svc.publish_exam_profile(conn, user["id"], profile_id, body.source_note)


# ---------- sozlamalar, e'lonlar, audit, davomat
@router.get("/settings")
def get_settings_(user=Depends(founder_only), conn=Depends(get_conn)):
    return sysset.get_all(conn)


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return sysset.put(conn, user["id"], key, body.value)


@router.post("/announcements", status_code=201)
def announce(body: AnnounceIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return notify.announce(conn, user["id"], body.title, body.body, body.branch_id, body.media_ids)


@router.get("/audit-logs")
def audit_logs(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0), actor_id: int | None = None, action: str | None = Query(None, max_length=60),
               entity_type: str | None = Query(None, max_length=60), date_from: str | None = Query(None, max_length=10), date_to: str | None = Query(None, max_length=10),
               q: str | None = Query(None, max_length=80), user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": svc.list_audit(conn, limit, offset, actor_id=actor_id, action=action or None, entity_type=entity_type or None,
                                    date_from=date_from or None, date_to=date_to or None, q=q or None), "facets": svc.audit_facets(conn) if offset == 0 else None}


@router.get("/audit-logs.csv")
def audit_logs_csv(actor_id: int | None = None, action: str | None = Query(None, max_length=60), entity_type: str | None = Query(None, max_length=60),
                   date_from: str | None = Query(None, max_length=10), date_to: str | None = Query(None, max_length=10), q: str | None = Query(None, max_length=80),
                   user=Depends(developer_only), conn=Depends(get_conn)):
    body = "\ufeff" + reports.audit_csv(conn, actor_id=actor_id, action=action or None, entity_type=entity_type or None, date_from=date_from or None, date_to=date_to or None, q=q or None)
    return Response(content=body, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="audit.csv"'})


# ---------- B-01 / U-01 / U-02: Boshqaruvchi uchun tahlil
@router.get("/overview")
def overview(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return insights.founder_overview(conn, branch_id)


@router.get("/at-risk")
def at_risk(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return insights.at_risk_all(conn, branch_id)


@router.get("/groups/{group_id}/heatmap")
def heatmap(group_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return insights.heatmap(conn, group_id)


# ---------- B-04: davlat imtihoni natijalari
class StateExamIn(BaseModel):
    student_id: int
    exam_date: str
    kind: str = "theory"
    result: str
    score: int | None = Field(default=None, ge=0, le=100)
    note: str | None = Field(default=None, max_length=500)


@router.get("/state-exams")
def state_exams(student_id: int | None = None, limit: int = Query(30, ge=1, le=50), offset: int = Query(0, ge=0), user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": insights.list_state_exams(conn, student_id, limit, offset)}


@router.post("/state-exams", status_code=201)
def add_state_exam(body: StateExamIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return insights.record_state_exam(conn, user["id"], body.student_id, body.exam_date, body.kind, body.result, body.score, body.note)


@router.delete("/state-exams/{exam_id}")
def del_state_exam(exam_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return insights.delete_state_exam(conn, user["id"], exam_id)


@router.get("/state-exams/stats")
def state_exam_stats(branch_id: int | None = None, user=Depends(founder_only), conn=Depends(get_conn)):
    return insights.state_exam_stats(conn, branch_id)


# ---------- O-05: savol xabarlari
class ReportHandleIn(BaseModel):
    action: str
    resolution: str | None = Field(default=None, max_length=500)
    mark_review: bool = False


@router.get("/question-reports")
def question_reports(status: str = Query("open"), limit: int = Query(30, ge=1, le=50), offset: int = Query(0, ge=0), user=Depends(founder_only), conn=Depends(get_conn)):
    return qreports.list_reports(conn, status, limit, offset)


@router.post("/question-reports/{report_id}")
def handle_report(report_id: int, body: ReportHandleIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return qreports.handle(conn, user["id"], report_id, body.action, body.resolution, body.mark_review)


# ---------- O-08: dars jadvali (eslatmalar uchun)
class ScheduleIn(BaseModel):
    items: list[dict] = Field(max_length=14)


@router.get("/groups/{group_id}/schedule")
def get_schedule(group_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": reminders.get_schedule(conn, group_id), "weekdays": reminders.WEEKDAYS}


@router.put("/groups/{group_id}/schedule")
def put_schedule(group_id: int, body: ScheduleIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": reminders.set_schedule(conn, user["id"], group_id, body.items)}


@router.get("/attendance")
def get_attendance(group_id: int, lesson_date: str, user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": teacher.get_attendance(conn, None, group_id, lesson_date)}


@router.post("/attendance")
def mark_attendance(body: AttendanceIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return teacher.mark_attendance(conn, user["id"], "founder", body.group_id, body.lesson_date,
                                   [r.model_dump() for r in body.records])


# ---------------------------------------------------------------- 2026 yil biletlari (import va rasmlar)
class TicketImageIn(BaseModel):
    ticket_number: int = Field(ge=1, le=9999)
    question_number: int = Field(ge=1, le=99)
    media_id: int


@router.get("/tickets/images")
def ticket_images(user=Depends(founder_only), conn=Depends(get_conn)):
    rows = conn.execute("SELECT source_ref FROM questions WHERE source_ref LIKE '2026:%' AND needs_image=1 AND deleted_at IS NULL").fetchall()
    waiting = sorted(tuple(int(x) for x in r[0].split(":")[1:]) for r in rows)
    total = conn.execute("SELECT COUNT(*) FROM questions WHERE source_ref LIKE '2026:%' AND deleted_at IS NULL").fetchone()[0]
    return {"total": total, "waiting": len(waiting), "list": [f"{t}-{q}" for t, q in waiting]}


@router.post("/tickets/image")
def ticket_image(body: TicketImageIn, user=Depends(founder_only), conn=Depends(get_conn)):
    from .. import bank_import
    return bank_import.attach_image(conn, body.ticket_number, body.question_number, body.media_id)
