from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..deps import current_user, developer_only, founder_only, get_conn
from ..services import site

router = APIRouter(prefix="/api/v1", tags=["site"])


class HelpIn(BaseModel):
    telegram: str = ""
    about: str = ""
    blocks: list = []


class PopupIn(BaseModel):
    title: str
    body: str = ""
    media_id: int | None = None
    link_label: str | None = None
    link_url: str | None = None
    roles: list[str]
    frequency: str
    is_active: bool = True
    starts_on: str | None = None
    ends_on: str | None = None


@router.get("/help")
def help_get(user=Depends(current_user), conn=Depends(get_conn)):
    d = site.help_get(conn)
    d["can_edit"] = user["real_role"] == "developer"
    return d


@router.put("/help")
def help_put(body: HelpIn, user=Depends(developer_only), conn=Depends(get_conn)):
    return site.help_put(conn, user["id"], body.telegram, body.about, body.blocks)


@router.get("/popups/pending")
def popups_pending(user=Depends(current_user), conn=Depends(get_conn)):
    return {"items": site.popups_pending(conn, user)}


@router.post("/popups/{popup_id}/seen")
def popup_seen(popup_id: int, user=Depends(current_user), conn=Depends(get_conn)):
    site.popup_seen(conn, user["id"], popup_id)
    return {"ok": True}


@router.get("/founder/popups")
def popups_list(user=Depends(founder_only), conn=Depends(get_conn)):
    return {"items": site.popup_list(conn), "roles": site.ROLE_LABELS}


@router.post("/founder/popups", status_code=201)
def popup_create(body: PopupIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return site.popup_save(conn, user["id"], body.model_dump())


@router.put("/founder/popups/{popup_id}")
def popup_update(popup_id: int, body: PopupIn, user=Depends(founder_only), conn=Depends(get_conn)):
    return site.popup_save(conn, user["id"], body.model_dump(), popup_id)


@router.delete("/founder/popups/{popup_id}")
def popup_delete(popup_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    site.popup_delete(conn, user["id"], popup_id)
    return {"ok": True}


@router.post("/founder/popups/{popup_id}/reset")
def popup_reset(popup_id: int, user=Depends(founder_only), conn=Depends(get_conn)):
    site.popup_reset_seen(conn, user["id"], popup_id)
    return {"ok": True}
