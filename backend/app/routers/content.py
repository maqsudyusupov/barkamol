"""Kontent boshqaruvi: Boshqaruvchi va Ustoz (ustoz uchun doira cheklovlari servis qatlamida)."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..deps import developer_only, founder_only, get_conn, staff_only
from ..services import assignments as asg, content, learning, materials, trash

router = APIRouter(prefix="/api/v1/content", tags=["content"])


class CategoryIn(BaseModel):
    name: str
    parent_id: int | None = None


class QuestionIn(BaseModel):
    category_id: int | None = None
    difficulty: int = 1
    content: dict


class QuestionUpdateIn(BaseModel):
    category_id: int | None = None
    difficulty: int | None = None
    content: dict | None = None


class ImportIn(BaseModel):
    items: list[dict]
    category_id: int | None = None
    publish: bool = False


class StatusIn(BaseModel):
    status: str


class TestIn(BaseModel):
    title: str
    question_ids: list[int] = []
    description: str | None = None
    category_id: int | None = None
    mode: str = "practice"
    time_limit_seconds: int | None = None
    shuffle_options: bool = True
    is_public: bool = False


class TestUpdateIn(BaseModel):
    title: str | None = None
    question_ids: list[int] | None = None
    description: str | None = None
    category_id: int | None = None
    mode: str | None = None
    time_limit_seconds: int | None = None
    shuffle_options: bool | None = None
    is_public: bool | None = None


class AssignIn(BaseModel):
    target_type: str
    target_id: int
    start_at: str
    deadline_at: str
    attempts_limit: int = 1
    pass_percent: int = 60


class LessonIn(BaseModel):
    title: str
    body: str = ""
    blocks: list[dict] | None = None
    category: str | None = None
    description: str | None = None
    media_ids: list[int] | None = None
    mini_test_id: int | None = None
    mini_questions: list[dict] | None = None


class LessonUpdateIn(BaseModel):
    title: str | None = None
    body: str | None = None
    blocks: list[dict] | None = None
    category: str | None = None
    description: str | None = None
    media_ids: list[int] | None = None
    mini_test_id: int | None = None
    mini_questions: list[dict] | None = None


class LessonAssignIn(BaseModel):
    group_ids: list[int]


# ---------- toifalar
@router.get("/categories")
def categories(user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": content.list_categories(conn)}


@router.post("/categories", status_code=201)
def create_category(body: CategoryIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return content.create_category(conn, user["id"], body.name, body.parent_id)


# ---------- savollar
@router.get("/questions")
def questions(status: str | None = None, category_id: int | None = None, q: str | None = None,
              limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
              user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": content.list_questions(conn, user["role"], user["id"], status, category_id, q, limit, offset)}


@router.post("/questions", status_code=201)
def create_question(body: QuestionIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.create_question(conn, user["id"], body.category_id, body.content, body.difficulty)


@router.post("/questions/import", status_code=201)
def import_questions(body: ImportIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.import_questions(conn, user["id"], body.items, body.category_id, body.publish, user["role"])


@router.put("/questions/{qid}")
def update_question(qid: int, body: QuestionUpdateIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.update_question(conn, user["id"], user["role"], qid, body.content, body.category_id, body.difficulty)


@router.post("/questions/{qid}/status")
def question_status(qid: int, body: StatusIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.set_question_status(conn, user["id"], user["role"], qid, body.status)


# ---------- testlar
@router.get("/tests")
def tests(status: str | None = None, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
          user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": content.list_tests(conn, user["role"], user["id"], status, limit, offset)}


@router.post("/tests", status_code=201)
def create_test(body: TestIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.create_test(conn, user["id"], **body.model_dump())


@router.get("/tests/{tid}")
def get_test(tid: int, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.get_test(conn, tid)


@router.put("/tests/{tid}")
def update_test(tid: int, body: TestUpdateIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.update_test(conn, user["id"], user["role"], tid, **body.model_dump())


@router.post("/tests/{tid}/status")
def test_status(tid: int, body: StatusIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.set_test_status(conn, user["id"], user["role"], tid, body.status)


@router.post("/tests/{tid}/assign", status_code=201)
def assign(tid: int, body: AssignIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.assign_test(conn, user["id"], user["role"], tid, **body.model_dump())


# ---------- darslar
@router.get("/lessons")
def lessons(status: str | None = None, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
            user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": content.list_lessons(conn, user["role"], user["id"], status, limit, offset)}


@router.post("/lessons", status_code=201)
def create_lesson(body: LessonIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.create_lesson(conn, user["id"], body.title, body.body, body.category, body.description, body.media_ids, body.mini_test_id, body.blocks, body.mini_questions)


@router.get("/lessons/{lid}")
def get_lesson(lid: int, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.get_lesson(conn, lid)


@router.put("/lessons/{lid}")
def update_lesson(lid: int, body: LessonUpdateIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.update_lesson(conn, user["id"], user["role"], lid, **body.model_dump())


@router.post("/lessons/{lid}/status")
def lesson_status(lid: int, body: StatusIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.set_lesson_status(conn, user["id"], user["role"], lid, body.status)


@router.post("/lessons/{lid}/assign", status_code=201)
def assign_lesson(lid: int, body: LessonAssignIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return content.assign_lesson(conn, user["id"], user["role"], lid, body.group_ids)


# ---------- materiallar
class MaterialIn(BaseModel):
    title: str
    description: str | None = None
    body: str | None = None
    blocks: list[dict] | None = None
    category: str | None = None
    media_ids: list[int] | None = None


@router.get("/materials")
def materials_list(status: str | None = None, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
                   user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": materials.list_staff(conn, user["role"], user["id"], status, limit, offset)}


@router.post("/materials", status_code=201)
def material_create(body: MaterialIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return materials.create(conn, user["id"], **body.model_dump())


@router.get("/materials/{mid}")
def material_get(mid: int, user=Depends(staff_only), conn=Depends(get_conn)):
    return materials.get(conn, mid)


@router.put("/materials/{mid}")
def material_update(mid: int, body: MaterialIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return materials.update(conn, user["id"], user["role"], mid, **body.model_dump())


@router.post("/materials/{mid}/status")
def material_status(mid: int, body: StatusIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return materials.set_status(conn, user["id"], user["role"], mid, body.status)


@router.post("/materials/{mid}/assign", status_code=201)
def material_assign(mid: int, body: LessonAssignIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return materials.assign(conn, user["id"], user["role"], mid, body.group_ids)


# ---------- biletlar
class TicketIn(BaseModel):
    title: str
    category: str | None = None
    question_ids: list[int]


class TicketUpdateIn(BaseModel):
    title: str | None = None
    category: str | None = None
    question_ids: list[int] | None = None


@router.get("/tickets")
def tickets(status: str | None = None, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
            user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": learning.list_tickets_staff(conn, user["role"], user["id"], status, limit, offset)}


@router.post("/tickets", status_code=201)
def ticket_create(body: TicketIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return learning.create_ticket(conn, user["id"], body.title, body.question_ids, body.category)


@router.get("/tickets/{tid}")
def ticket_get(tid: int, user=Depends(staff_only), conn=Depends(get_conn)):
    return learning.get_ticket(conn, tid)


@router.put("/tickets/{tid}")
def ticket_update(tid: int, body: TicketUpdateIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return learning.update_ticket(conn, user["id"], user["role"], tid, **body.model_dump())


@router.post("/tickets/{tid}/status")
def ticket_status(tid: int, body: StatusIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return learning.set_ticket_status(conn, user["id"], user["role"], tid, body.status)


# ---------- savol sifati
class ReviewIn(BaseModel):
    review_required: bool


@router.post("/questions/{qid}/review-required")
def question_review(qid: int, body: ReviewIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return learning.set_review_required(conn, user["id"], qid, body.review_required)


# ---------- yo'l belgilari (boshqarish)
class SignIn(BaseModel):
    group_name: str
    name: str
    meaning: str
    code: str | None = None
    usage_note: str | None = None
    similar_ids: list[int] = []
    media_id: int | None = None
    question_ids: list[int] = []
    status: str = "draft"


@router.get("/signs")
def signs(group_name: str | None = None, q: str | None = None, user=Depends(staff_only), conn=Depends(get_conn)):
    return learning.list_signs(conn, True, group_name, q)


@router.get("/signs/{sid}")
def sign_get(sid: int, user=Depends(staff_only), conn=Depends(get_conn)):
    return learning.get_sign(conn, sid, True)


@router.post("/signs", status_code=201)
def sign_create(body: SignIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return learning.save_sign(conn, user["id"], None, **body.model_dump())


@router.put("/signs/{sid}")
def sign_update(sid: int, body: SignIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return learning.save_sign(conn, user["id"], sid, **body.model_dump())


# ---------- korzinka
class TrashIn(BaseModel):
    kind: str
    id: int


@router.get("/trash")
def trash_list(kind: str | None = None, user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": trash.list_trash(conn, user["id"], user["role"], kind)}


@router.post("/trash/delete")
def trash_delete(body: TrashIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return trash.delete_item(conn, user["id"], user["role"], body.kind, body.id)


@router.post("/trash/restore")
def trash_restore(body: TrashIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return trash.restore_item(conn, user["id"], user["role"], body.kind, body.id)


@router.post("/trash/purge")
def trash_purge(body: TrashIn, user=Depends(developer_only), conn=Depends(get_conn)):
    return trash.purge_item(conn, user["id"], body.kind, body.id)


@router.post("/trash/purge-all")
def trash_purge_all(user=Depends(developer_only), conn=Depends(get_conn)):
    return trash.purge_all(conn, user["id"])


# ---------- Biriktirish markazi
class BulkContentIn(BaseModel):
    kind: str = Field(pattern="^(lesson|material)$")
    item_ids: list[int] = Field(max_length=100)
    group_ids: list[int] = Field(default_factory=list, max_length=100)
    mode: str = Field(default="add", pattern="^(add|remove|set)$")


class BulkTestsIn(BaseModel):
    test_ids: list[int] = Field(max_length=100)
    group_ids: list[int] = Field(max_length=100)
    start_at: str
    deadline_at: str
    attempts_limit: int = 1
    pass_percent: int = 60


@router.get("/assign/targets")
def assign_targets(user=Depends(staff_only), conn=Depends(get_conn)):
    return {"items": asg.targets(conn, user["id"], user["role"])}


@router.get("/assign/overview")
def assign_overview(kind: str = Query(...), ids: str = Query(..., max_length=900), user=Depends(staff_only), conn=Depends(get_conn)):
    try:
        lst = [int(x) for x in ids.split(",") if x.strip()]
    except ValueError:
        lst = []
    return {"items": asg.overview(conn, user["id"], user["role"], kind, lst)}


@router.post("/assign/bulk")
def assign_bulk(body: BulkContentIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return asg.bulk_content(conn, user["id"], user["role"], body.kind, body.item_ids, body.group_ids, body.mode)


@router.post("/assign/tests", status_code=201)
def assign_tests(body: BulkTestsIn, user=Depends(staff_only), conn=Depends(get_conn)):
    return asg.bulk_tests(conn, user["id"], user["role"], body.test_ids, body.group_ids, body.start_at, body.deadline_at, body.attempts_limit, body.pass_percent)


@router.post("/test-assignments/{aid}/revoke")
def revoke_assignment(aid: int, user=Depends(staff_only), conn=Depends(get_conn)):
    return asg.revoke_test(conn, user["id"], user["role"], aid)
