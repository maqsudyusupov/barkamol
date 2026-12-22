"""O'quvchi paneli va imtihon/test jarayoni. Har bir so'rov student_id = joriy foydalanuvchi bilan cheklangan."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..deps import get_conn, student_only
from ..services import content, exam, finance, flashcards, learning, materials, points, qreports, student as svc

router = APIRouter(prefix="/api/v1", tags=["student"])


class StartIn(BaseModel):
    kind: str = Field(pattern="^(exam|practice|assignment)$")
    profile_id: int | None = None
    test_id: int | None = None
    assignment_id: int | None = None
    category_ids: list[int] | None = None
    count: int | None = None
    mistakes_only: bool = False
    saved_only: bool = False
    review_only: bool = False
    mode: str | None = Field(default=None, pattern="^(marathon|daily|simulator)$")
    ticket_id: int | None = None
    sign_id: int | None = None
    lesson_id: int | None = None
    feedback: str | None = Field(default=None, pattern="^(immediate|after_submit)$")


class BookmarkIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class AnswerIn(BaseModel):
    question_id: int
    selected: list[str]
    response_time_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class FlagIn(BaseModel):
    question_id: int
    flagged: bool


# ---------- panel
@router.get("/student/dashboard")
def dashboard(user=Depends(student_only), conn=Depends(get_conn)):
    return svc.dashboard(conn, user["id"])


@router.get("/student/profile")
def profile(user=Depends(student_only), conn=Depends(get_conn)):
    return svc.profile(conn, user["id"])


@router.get("/student/lessons")
def lessons(user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": svc.lessons(conn, user["id"])}


@router.get("/student/lessons/{lesson_id}")
def lesson(lesson_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.get_lesson(conn, user["id"], lesson_id)


@router.post("/student/lessons/{lesson_id}/complete")
def complete(lesson_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.complete_lesson(conn, user["id"], lesson_id)


@router.get("/student/materials")
def materials_list(user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": materials.list_for_student(conn, user["id"])}


@router.get("/student/materials/{mid}")
def material(mid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return materials.get_for_student(conn, user["id"], mid)


@router.get("/student/tests")
def tests(user=Depends(student_only), conn=Depends(get_conn)):
    return svc.tests(conn, user["id"])


@router.get("/student/attendance")
def attendance(user=Depends(student_only), conn=Depends(get_conn)):
    return svc.attendance(conn, user["id"])


@router.get("/student/finance")
def my_finance(user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": finance.student_finance(conn, user["id"])}


@router.get("/student/stats")
def stats(user=Depends(student_only), conn=Depends(get_conn)):
    return exam.stats(conn, user["id"])


@router.get("/student/categories")
def categories(user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": content.list_categories(conn)}


# ---------- test / imtihon
@router.get("/exam/profiles")
def profiles(user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": exam.available_profiles(conn)}


@router.post("/exam/start", status_code=201)
def start(body: StartIn, user=Depends(student_only), conn=Depends(get_conn)):
    return exam.start_attempt(conn, user["id"], **body.model_dump())


@router.get("/exam/current")
def current(user=Depends(student_only), conn=Depends(get_conn)):
    return {"current": exam.current_attempt(conn, user["id"])}


@router.get("/exam/history")
def history(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
            user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": exam.history(conn, user["id"], limit, offset)}


@router.get("/exam/{attempt_id}")
def get_attempt(attempt_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return exam.get_attempt(conn, user["id"], attempt_id)


@router.post("/exam/{attempt_id}/answer")
def answer(attempt_id: int, body: AnswerIn, user=Depends(student_only), conn=Depends(get_conn)):
    return exam.answer(conn, user["id"], attempt_id, body.question_id, body.selected, body.response_time_ms)


@router.post("/exam/{attempt_id}/flag")
def flag(attempt_id: int, body: FlagIn, user=Depends(student_only), conn=Depends(get_conn)):
    return exam.flag_question(conn, user["id"], attempt_id, body.question_id, body.flagged)


@router.post("/exam/{attempt_id}/submit")
def submit(attempt_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return exam.submit(conn, user["id"], attempt_id)


@router.get("/exam/{attempt_id}/result")
def result(attempt_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return exam.get_result(conn, user["id"], attempt_id)


# ---------- o'quv tajribasi (References v2)
class GoalsIn(BaseModel):
    daily_target: int
    weekly_target: int
    reminder_enabled: bool = False
    exam_date: str | None = Field(default=None, max_length=10)


@router.get("/student/tickets")
def my_tickets(user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": learning.list_tickets_student(conn, user["id"])}


@router.get("/student/leaderboard")
def leaderboard(scope: str = Query("group"), period: str = Query("week"), user=Depends(student_only), conn=Depends(get_conn)):
    return points.leaderboard_for_student(conn, user["id"], scope, period)


@router.get("/student/mistakes")
def my_mistakes(status: str = Query("active"), limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                user=Depends(student_only), conn=Depends(get_conn)):
    return learning.mistakes(conn, user["id"], status, limit, offset)


@router.get("/student/topic-stats")
def topic_stats(user=Depends(student_only), conn=Depends(get_conn)):
    return learning.topic_stats(conn, user["id"])


@router.get("/student/goals")
def goals(user=Depends(student_only), conn=Depends(get_conn)):
    return {**learning.get_goals(conn, user["id"]), "streak": learning.streak(conn, user["id"])}


@router.put("/student/goals")
def set_goals(body: GoalsIn, user=Depends(student_only), conn=Depends(get_conn)):
    return learning.set_goals(conn, user["id"], body.daily_target, body.weekly_target, body.reminder_enabled, body.exam_date)


@router.get("/student/readiness")
def readiness(user=Depends(student_only), conn=Depends(get_conn)):
    return learning.readiness(conn, user["id"])


@router.get("/student/activity")
def activity(weeks: int = Query(12, ge=4, le=26), user=Depends(student_only), conn=Depends(get_conn)):
    return learning.activity_calendar(conn, user["id"], weeks)


@router.get("/student/bookmarks")
def bookmarks(user=Depends(student_only), conn=Depends(get_conn)):
    return learning.list_bookmarks(conn, user["id"])


@router.put("/student/bookmarks/{qid}")
def bookmark_put(qid: int, body: BookmarkIn, user=Depends(student_only), conn=Depends(get_conn)):
    return learning.save_bookmark(conn, user["id"], qid, body.note)


@router.delete("/student/bookmarks/{qid}")
def bookmark_del(qid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return learning.remove_bookmark(conn, user["id"], qid)


@router.get("/student/signs")
def signs(group_name: str | None = None, q: str | None = None, user=Depends(student_only), conn=Depends(get_conn)):
    return learning.list_signs(conn, False, group_name, q)


@router.get("/student/signs/deck")
def signs_deck(group_name: str | None = None, limit: int = Query(20, ge=1, le=50), user=Depends(student_only), conn=Depends(get_conn)):
    return flashcards.deck(conn, user["id"], group_name, limit)


@router.get("/student/signs/quiz")
def signs_quiz(n: int = Query(10, ge=3, le=20), group_name: str | None = None, user=Depends(student_only), conn=Depends(get_conn)):
    return flashcards.quiz(conn, n, group_name)


@router.get("/student/signs/{sid}")
def sign(sid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return learning.get_sign(conn, sid, False)


# ---------- O-03: xato izohi
@router.get("/student/mistakes/{qid}/explain")
def explain_mistake(qid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return learning.explain_mistake(conn, user["id"], qid)


# ---------- O-05: savolda muammo bor
class ReportIn(BaseModel):
    reason: str
    comment: str | None = Field(default=None, max_length=500)


@router.post("/student/questions/{qid}/report", status_code=201)
def report_question(qid: int, body: ReportIn, user=Depends(student_only), conn=Depends(get_conn)):
    return qreports.report(conn, user["id"], qid, body.reason, body.comment)


# ---------- O-04: belgi flashcard'lari va mini-test (XP yo'q)
class RateIn(BaseModel):
    known: bool


class QuizCheckIn(BaseModel):
    choice_id: int


@router.post("/student/signs/{sid}/rate")
def signs_rate(sid: int, body: RateIn, user=Depends(student_only), conn=Depends(get_conn)):
    return flashcards.rate(conn, user["id"], sid, body.known)


@router.post("/student/signs/{sid}/quiz-check")
def signs_quiz_check(sid: int, body: QuizCheckIn, user=Depends(student_only), conn=Depends(get_conn)):
    return flashcards.check(conn, sid, body.choice_id)
