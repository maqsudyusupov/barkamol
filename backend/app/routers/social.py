"""O'quvchilar profili, qidiruv, do'stlik va medallar. Ijtimoiy endpointlar faqat o'quvchilar uchun; medal sozlamalari faqat Dasturchi uchun."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..deps import developer_only, get_conn, student_only
from ..services import achievements, social

router = APIRouter(prefix="/api/v1", tags=["social"])


class PrivacyIn(BaseModel):
    show_birth_date: bool | None = None
    show_online: bool | None = None


class MedalCfgIn(BaseModel):
    enabled: bool | None = None
    thresholds: list[int] | None = Field(default=None, max_length=15)
    params: dict[str, int] | None = None


@router.get("/social/search")
def search(q: str = Query("", max_length=60), user=Depends(student_only), conn=Depends(get_conn)):
    return social.search(conn, user["id"], q)


@router.get("/social/profile/{uid}")
def profile(uid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return social.get_profile(conn, user["id"], uid)


@router.put("/social/privacy")
def privacy(body: PrivacyIn, user=Depends(student_only), conn=Depends(get_conn)):
    return social.set_privacy(conn, user["id"], body.show_birth_date, body.show_online)


@router.get("/social/medals")
def my_medals(user=Depends(student_only), conn=Depends(get_conn)):
    return achievements.my_medals(conn, user["id"])


@router.get("/social/friends")
def friends(user=Depends(student_only), conn=Depends(get_conn)):
    return social.lists(conn, user["id"])


@router.get("/social/counts")
def counts(user=Depends(student_only), conn=Depends(get_conn)):
    return social.counts(conn, user["id"])


@router.post("/social/friends/{uid}/request", status_code=201)
def request_friend(uid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return social.send_request(conn, user["id"], uid)


@router.post("/social/requests/{rid}/accept")
def accept(rid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return social.respond(conn, user["id"], rid, True)


@router.post("/social/requests/{rid}/decline")
def decline(rid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return social.respond(conn, user["id"], rid, False)


@router.delete("/social/friends/{uid}")
def remove_friend(uid: int, user=Depends(student_only), conn=Depends(get_conn)):
    return social.cancel_or_remove(conn, user["id"], uid)


# ---- Dasturchi: medal sozlamalari
@router.get("/developer/medals")
def medal_config(user=Depends(developer_only), conn=Depends(get_conn)):
    return {"items": achievements.list_config(conn)}


@router.put("/developer/medals/{code}")
def medal_update(code: str, body: MedalCfgIn, user=Depends(developer_only), conn=Depends(get_conn)):
    return achievements.update_config(conn, user["id"], code, body.enabled, body.thresholds, body.params)


@router.post("/developer/medals/{code}/reset")
def medal_reset(code: str, user=Depends(developer_only), conn=Depends(get_conn)):
    return achievements.update_config(conn, user["id"], code, reset=True)


@router.post("/developer/medals/recalc")
def medal_recalc(user=Depends(developer_only), conn=Depends(get_conn)):
    return achievements.recalc_all(conn, user["id"])
