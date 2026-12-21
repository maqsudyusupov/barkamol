from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from ..config import Settings
from ..deps import current_user, get_conn, settings
from ..errors import ServiceError
from pydantic import BaseModel

from ..services import profile, telegram

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


@router.get("")
def get_profile(user=Depends(current_user), conn=Depends(get_conn)):
    return profile.get_profile(conn, user["id"])


@router.post("/avatar")
async def set_avatar(request: Request, filename: str = "profil", user=Depends(current_user), conn=Depends(get_conn),
                     cfg: Settings = Depends(settings)):
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > profile.AVATAR_MAX + 1024:
        raise ServiceError(413, "too_large", "Profil rasmi 2 MB dan oshmasligi kerak.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > profile.AVATAR_MAX:
            raise ServiceError(413, "too_large", "Profil rasmi 2 MB dan oshmasligi kerak.")
    return await run_in_threadpool(profile.set_avatar, conn, cfg.media_dir, user["id"], filename, bytes(data))


@router.delete("/avatar")
def remove_avatar(user=Depends(current_user), conn=Depends(get_conn)):
    return profile.remove_avatar(conn, user["id"])


class TgPrefsIn(BaseModel):
    reminders: bool


@router.get("/telegram")
def tg_status(user=Depends(current_user), conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    return telegram.status(conn, cfg, user["id"])


@router.post("/telegram/code")
def tg_code(user=Depends(current_user), conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    return telegram.create_link_code(conn, cfg, user["id"])


@router.put("/telegram")
def tg_prefs(body: TgPrefsIn, user=Depends(current_user), conn=Depends(get_conn)):
    return telegram.set_reminders(conn, user["id"], body.reminders)


@router.delete("/telegram")
def tg_unlink(user=Depends(current_user), conn=Depends(get_conn)):
    return telegram.unlink(conn, user["id"])
