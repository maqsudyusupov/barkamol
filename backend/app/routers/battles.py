"""Student Battle API. Faqat o'quvchilar uchun; har so'rov joriy o'quvchi bilan cheklanadi, CSRF `current_user` ichida tekshiriladi."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..deps import get_conn, student_only
from ..services import battles as svc

router = APIRouter(prefix="/api/v1/battles", tags=["battles"])


class CreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    source: str = Field(default="bank", pattern="^(bank|test)$")
    category_ids: list[int] | None = Field(default=None, max_length=50)
    test_id: int | None = None
    question_count: int
    timed: bool = False
    game_mode: str = Field(pattern="^(accuracy|kahoot)$")
    max_players: int


class AnswerIn(BaseModel):
    order_number: int = Field(ge=1, le=100)
    selected: list[str] = Field(min_length=1, max_length=10)


@router.get("")
def open_battles(user=Depends(student_only), conn=Depends(get_conn)):
    return svc.list_open(conn, user["id"])


@router.post("", status_code=201)
def create(body: CreateIn, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.create_battle(conn, user["id"], body.title, body.source, body.category_ids, body.test_id, body.question_count,
                             body.timed, body.game_mode, body.max_players)


@router.get("/history")
def history(limit: int = Query(20, ge=1, le=20), user=Depends(student_only), conn=Depends(get_conn)):
    return {"items": svc.history(conn, user["id"], limit)}


@router.get("/{battle_id}")
def state(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.get_state(conn, user["id"], battle_id)


@router.post("/{battle_id}/join")
def join(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.join(conn, user["id"], battle_id)


@router.post("/{battle_id}/leave")
def leave(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.leave(conn, user["id"], battle_id)


@router.post("/{battle_id}/cancel")
def cancel(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.cancel(conn, user["id"], battle_id)


@router.post("/{battle_id}/start")
def start(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.start(conn, user["id"], battle_id)


@router.get("/{battle_id}/question")
def question(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.get_question(conn, user["id"], battle_id)


class ServedIn(BaseModel):
    order_number: int = Field(ge=1, le=100)


@router.get("/{battle_id}/questions")
def questions(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.get_questions(conn, user["id"], battle_id)


@router.post("/{battle_id}/served")
def served(battle_id: int, body: ServedIn, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.mark_served(conn, user["id"], battle_id, body.order_number)


@router.post("/{battle_id}/answer")
def answer(battle_id: int, body: AnswerIn, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.answer(conn, user["id"], battle_id, body.order_number, body.selected)


@router.get("/{battle_id}/results")
def results(battle_id: int, user=Depends(student_only), conn=Depends(get_conn)):
    return svc.results(conn, user["id"], battle_id)
