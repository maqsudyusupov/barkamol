from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ..deps import current_user, get_conn
from ..services import notify

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


class ReadIn(BaseModel):
    id: int | None = None   # bo'sh bo'lsa hammasi o'qilgan deb belgilanadi


@router.get("")
def list_(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0),
          user=Depends(current_user), conn=Depends(get_conn)):
    return {"items": notify.list_for(conn, user["id"], limit, offset), "unread": notify.unread(conn, user["id"])}


@router.post("/read")
def read(body: ReadIn, user=Depends(current_user), conn=Depends(get_conn)):
    notify.mark_read(conn, user["id"], body.id)
    return {"ok": True}
