from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..deps import get_conn, teacher_only
from ..services import notify, teacher as svc, teacher_practice as tp

router = APIRouter(prefix="/api/v1/teacher", tags=["teacher"])


class AttRecord(BaseModel):
    student_id: int
    status: str
    note: str | None = None


class AttendanceIn(BaseModel):
    group_id: int
    lesson_date: str
    records: list[AttRecord]


class MessageIn(BaseModel):
    group_id: int
    title: str
    body: str
    media_ids: list[int] | None = None


@router.post("/messages", status_code=201)
def message(body: MessageIn, user=Depends(teacher_only), conn=Depends(get_conn)):
    return notify.message_group(conn, user["id"], body.group_id, body.title, body.body, body.media_ids)


@router.get("/groups")
def groups(user=Depends(teacher_only), conn=Depends(get_conn)):
    return {"items": svc.my_groups(conn, user["id"])}


@router.get("/groups/{group_id}/students")
def students(group_id: int, user=Depends(teacher_only), conn=Depends(get_conn)):
    return {"items": svc.group_students(conn, user["id"], group_id)}


@router.get("/groups/{group_id}/results")
def results(group_id: int, limit: int = Query(50, ge=1, le=200), user=Depends(teacher_only), conn=Depends(get_conn)):
    return {"items": svc.group_results(conn, user["id"], group_id, limit)}


@router.get("/groups/{group_id}/mistakes")
def group_mistakes(group_id: int, user=Depends(teacher_only), conn=Depends(get_conn)):
    return svc.group_mistakes(conn, user["id"], group_id)


@router.get("/groups/{group_id}/leaderboard")
def group_board(group_id: int, period: str = Query("week"), user=Depends(teacher_only), conn=Depends(get_conn)):
    from ..services import points
    from ..services.teacher_scope import ensure_teacher_group
    ensure_teacher_group(conn, user["id"], group_id)
    return points.leaderboard_for_staff(conn, "group", period, group_id=group_id)


@router.get("/students/{student_id}")
def student(student_id: int, user=Depends(teacher_only), conn=Depends(get_conn)):
    return svc.student_overview(conn, user["id"], student_id)


@router.get("/attempts/{attempt_id}")
def attempt(attempt_id: int, user=Depends(teacher_only), conn=Depends(get_conn)):
    return svc.attempt_review(conn, user["id"], attempt_id)


@router.get("/attendance")
def get_attendance(group_id: int, lesson_date: str, user=Depends(teacher_only), conn=Depends(get_conn)):
    return {"items": svc.get_attendance(conn, user["id"], group_id, lesson_date)}


@router.post("/attendance")
def mark_attendance(body: AttendanceIn, user=Depends(teacher_only), conn=Depends(get_conn)):
    return svc.mark_attendance(conn, user["id"], "teacher", body.group_id, body.lesson_date,
                               [r.model_dump() for r in body.records])


class PracticeIn(BaseModel):
    source: str = Field(pattern="^(bank|ticket|group_mistakes|student_mistakes|question)$")
    group_id: int | None = None
    student_id: int | None = None
    ticket_id: int | None = None
    question_id: int | None = None
    category_ids: list[int] | None = Field(default=None, max_length=50)
    count: int = Field(default=10, ge=1, le=40)


class CheckIn(BaseModel):
    question_id: int
    selected: list[str] = Field(min_length=1, max_length=10)


@router.get("/groups/{group_id}/questions/{qid}")
def group_question(group_id: int, qid: int, user=Depends(teacher_only), conn=Depends(get_conn)):
    return tp.question_view(conn, user["id"], group_id, qid)


@router.post("/practice")
def practice_start(body: PracticeIn, user=Depends(teacher_only), conn=Depends(get_conn)):
    return tp.start(conn, user["id"], body.source, body.group_id, body.student_id, body.ticket_id, body.category_ids, body.count, body.question_id)


@router.post("/practice/check")
def practice_check(body: CheckIn, user=Depends(teacher_only), conn=Depends(get_conn)):
    return tp.check(conn, body.question_id, body.selected)
