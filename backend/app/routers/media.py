"""Media yuklash va xizmat qilish. Yuklash: faqat Boshqaruvchi/Ustoz (xom bayt oqimi — qo'shimcha kutubxona talab qilinmaydi).
Ko'rish: tizimga kirgan har qanday foydalanuvchi (fayllar faqat kontent ichida ko'rsatiladi)."""
import hashlib
import os
import secrets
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
    """Fayl diskka oqim bilan yoziladi (RAMda 50 MB ushlanmaydi): sha256 yo'lda hisoblanadi, tur — birinchi baytlardan aniqlanadi,
    hajm limiti turga qarab darhol qo'llanadi (haddan oshsa yozish to'xtaydi). Vaqtinchalik fayl media papkasi ichida, veb-ildizdan tashqarida."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > media.MAX_UPLOAD + 1024:
        raise ServiceError(413, "too_large", "Fayl juda katta.")
    os.makedirs(cfg.media_dir, exist_ok=True)
    tmp = os.path.join(cfg.media_dir, f".up-{secrets.token_hex(12)}.part")
    sha, size, head, limit = hashlib.sha256(), 0, b"", media.MAX_UPLOAD
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                if not chunk:
                    continue
                if len(head) < 32:
                    head += chunk[:32 - len(head)]
                    if len(head) >= 32:       # tur aniq bo'ldi: o'sha tur limiti
                        info = media.sniff(head)
                        if not info:
                            raise ServiceError(415, "unsupported_media", "Fayl turi qo'llab-quvvatlanmaydi. Ruxsat: JPG, PNG, WebP, GIF, MP4, WebM, PDF.")
                        limit = media.LIMITS[info[0]]
                size += len(chunk)
                if size > limit:
                    raise ServiceError(413, "too_large", "Fayl juda katta.")
                sha.update(chunk)
                f.write(chunk)
        return await run_in_threadpool(media.save_file, conn, cfg.media_dir, user["id"], filename, tmp, size, sha.hexdigest(), head, alt, source, license)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


@router.get("/{media_id}")
def serve(media_id: int, user=Depends(current_user), conn=Depends(get_conn), cfg: Settings = Depends(settings)):
    path, mime, name = media.file_for(conn, cfg.media_dir, media_id)
    safe = urllib.parse.quote(name)
    headers = {"Cache-Control": "private, max-age=86400", "Content-Disposition": f"inline; filename*=UTF-8''{safe}"}
    if mime != "application/pdf":   # brauzerning PDF ko'rgichi qum qutisi (sandbox) CSP ostida ishlamaydi
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return FileResponse(path, media_type=mime, headers=headers)
