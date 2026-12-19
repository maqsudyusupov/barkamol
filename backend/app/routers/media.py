"""Media yuklash va xizmat qilish. Yuklash: faqat Boshqaruvchi/Ustoz (xom bayt oqimi — qo'shimcha kutubxona talab qilinmaydi).
Ko'rish: tizimga kirgan har qanday foydalanuvchi (fayllar faqat kontent ichida ko'rsatiladi)."""
import os
import urllib.parse

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from ..config import Settings
from ..deps import current_user, get_conn, settings, staff_only
from ..errors import ServiceError
from ..services import media

router = APIRouter(prefix="/api/v1/media", tags=["media"])


@router.post("", status_code=201)
async def upload(request: Request, filename: str = "fayl", alt: str | None = None, source: str | None = None,
                 license: str | None = None, user=Depends(staff_only), conn=Depends(get_conn),
                 cfg: Settings = Depends(settings)):
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > media.MAX_UPLOAD + 1024:
        raise ServiceError(413, "too_large", "Fayl juda katta.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > media.MAX_UPLOAD:
            raise ServiceError(413, "too_large", "Fayl juda katta.")
    return await run_in_threadpool(media.save, conn, cfg.media_dir, user["id"], filename, bytes(data), alt, source, license)


@router.get("/{media_id}")
def serve(media_id: int, user=Depends(current_user), conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    path, mime, name = media.file_for(conn, cfg.media_dir, media_id)
    safe = urllib.parse.quote(name)
    headers = {"Cache-Control": "private, max-age=86400", "Content-Disposition": f"inline; filename*=UTF-8''{safe}"}
    if mime != "application/pdf":   # brauzerning PDF ko'rgichi qum qutisi (sandbox) CSP ostida ishlamaydi
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return FileResponse(path, media_type=mime, headers=headers)
