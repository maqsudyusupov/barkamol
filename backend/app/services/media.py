"""Media: rasm, GIF, video, PDF (spetsifikatsiya: media_assets, MIME/hajm tekshiruvi, checksum, manba/litsenziya).

* Fayl turi kengaytmadan emas, FAYL MAZMUNIDAN (magic bytes) aniqlanadi; SVG/HTML qabul qilinmaydi (XSS xavfi).
* Fayl nomi serverda checksum asosida beriladi; foydalanuvchi nomi faqat ko'rsatish uchun saqlanadi.
* Bir xil fayl ikki marta yuklansa, diskda bitta nusxa saqlanadi.
"""
import hashlib
import json
import os

from ..db import tx, utcnow
from .common import need

MB = 1024 * 1024
LIMITS = {"image": 5 * MB, "gif": 10 * MB, "video": 50 * MB, "pdf": 20 * MB}
MAX_UPLOAD = max(LIMITS.values())
KIND_LABEL = {"image": "Rasm", "gif": "GIF", "video": "Video", "pdf": "PDF"}


def sniff(data: bytes):
    """(kind, mime, ext) yoki None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image", "image/png", "png"
    if data[:3] == b"\xff\xd8\xff":
        return "image", "image/jpeg", "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif", "image/gif", "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "image/webp", "webp"
    if data[4:8] == b"ftyp":
        return "video", "video/mp4", "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "video", "video/webm", "webm"
    if data[:5] == b"%PDF-":
        return "pdf", "application/pdf", "pdf"
    return None


def url_of(media_id: int) -> str:
    return f"/api/v1/media/{media_id}"


def _ref(r) -> dict:
    return {"id": r["id"], "kind": r["kind"], "mime": r["mime"], "url": url_of(r["id"]), "filename": r["filename"],
            "size_bytes": r["size_bytes"], "alt": r["alt_text"] or "", "source": r["source"], "license": r["license"]}


def _insert(conn, actor_id: int, filename: str, kind: str, mime: str, size: int, digest: str, rel: str,
            alt_text, source, license_) -> dict:
    name = os.path.basename((filename or "fayl").replace("\\", "/"))[:120] or "fayl"
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>"')[:120] or "fayl"     # ko'rsatish uchun nom: boshqaruv/HTML belgilarisiz
    clean = lambda v, n: (str(v).strip()[:n] or None) if v else None
    with tx(conn):
        cur = conn.execute(
            "INSERT INTO media_assets(filename,kind,mime,size_bytes,checksum,path,alt_text,source,license,uploaded_by,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (name, kind, mime, size, digest, rel, clean(alt_text, 300), clean(source, 300), clean(license_, 120),
             actor_id, utcnow()))
    return get(conn, cur.lastrowid)


def classify(head: bytes, size: int):
    """(kind, mime, ext) — fayl boshi bo'yicha; hajm turiga ko'ra tekshiriladi."""
    need(size > 0, 422, "validation", "Fayl bo'sh.")
    info = sniff(head[:32])
    need(info, 415, "unsupported_media", "Fayl turi qo'llab-quvvatlanmaydi. Ruxsat: JPG, PNG, WebP, GIF, MP4, WebM, PDF.")
    need(size <= LIMITS[info[0]], 413, "too_large", f"{KIND_LABEL[info[0]]} hajmi {LIMITS[info[0]] // MB} MB dan oshmasligi kerak.")
    return info


def save(conn, media_dir: str, actor_id: int, filename: str, data: bytes, alt_text: str | None = None,
         source: str | None = None, license_: str | None = None) -> dict:
    need(data, 422, "validation", "Fayl bo'sh.")
    kind, mime, ext = classify(data, len(data))
    digest = hashlib.sha256(data).hexdigest()
    rel = f"{digest[:2]}/{digest}.{ext}"
    full = os.path.join(media_dir, rel)
    if not os.path.exists(full):
        os.makedirs(os.path.dirname(full), exist_ok=True)
        tmp = full + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, full)
    return _insert(conn, actor_id, filename, kind, mime, len(data), digest, rel, alt_text, source, license_)


def save_file(conn, media_dir: str, actor_id: int, filename: str, tmp_path: str, size: int, digest: str, head: bytes,
              alt_text=None, source=None, license_=None) -> dict:
    """Oqim bilan yuklangan fayl (xotiraga to'liq o'qilmaydi): vaqtinchalik fayl -> sha256 nom bilan joyiga ko'chiriladi."""
    kind, mime, ext = classify(head, size)
    rel = f"{digest[:2]}/{digest}.{ext}"
    full = os.path.join(media_dir, rel)
    if os.path.exists(full):
        os.remove(tmp_path)                      # xuddi shu fayl bor — bitta nusxa
    else:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        os.replace(tmp_path, full)
    return _insert(conn, actor_id, filename, kind, mime, size, digest, rel, alt_text, source, license_)


def get(conn, media_id: int) -> dict:
    r = conn.execute("SELECT * FROM media_assets WHERE id=?", (media_id,)).fetchone()
    need(r, 404, "not_found", "Fayl topilmadi.")
    return _ref(r)


def file_for(conn, media_dir: str, media_id: int):
    r = conn.execute("SELECT * FROM media_assets WHERE id=?", (media_id,)).fetchone()
    need(r, 404, "not_found", "Fayl topilmadi.")
    full = os.path.join(media_dir, r["path"])
    need(os.path.isfile(full), 404, "not_found", "Fayl topilmadi.")
    return full, r["mime"], r["filename"]


def refs(conn, ids) -> list[dict]:
    out = []
    for i in ids or []:
        r = conn.execute("SELECT * FROM media_assets WHERE id=?", (int(i),)).fetchone()
        if r:
            out.append(_ref(r))
    return out


def check_ids(conn, ids, max_items: int = 10) -> list[int]:
    need(isinstance(ids, list) and len(ids) <= max_items, 422, "validation", f"Ko'pi bilan {max_items} ta fayl biriktirish mumkin.")
    clean: list[int] = []
    for i in ids:
        need(isinstance(i, int) and not isinstance(i, bool), 422, "validation", "Fayl identifikatori noto'g'ri.")
        need(conn.execute("SELECT 1 FROM media_assets WHERE id=?", (i,)).fetchone(), 422, "validation", f"Fayl #{i} topilmadi.")
        if i not in clean:
            clean.append(i)
    return clean


def set_links(conn, owner_type: str, owner_id: int, ids: list[int]) -> None:
    """Tranzaksiya ichida chaqiriladi."""
    conn.execute("DELETE FROM media_links WHERE owner_type=? AND owner_id=?", (owner_type, owner_id))
    for pos, i in enumerate(ids):
        conn.execute("INSERT INTO media_links(owner_type,owner_id,media_id,position) VALUES (?,?,?,?)", (owner_type, owner_id, i, pos))


def links(conn, owner_type: str, owner_id: int) -> list[dict]:
    ids = [r[0] for r in conn.execute("SELECT media_id FROM media_links WHERE owner_type=? AND owner_id=? ORDER BY position",
                                      (owner_type, owner_id))]
    return refs(conn, ids)


def question_ref(conn, value):
    """Savol kontentidagi media: id (int), {"id":..} yoki None -> to'liq havola. Mavjud bo'lmasa xato."""
    if not value:
        return None
    mid = value.get("id") if isinstance(value, dict) else value
    need(isinstance(mid, int) and not isinstance(mid, bool), 422, "validation", "Savol rasmi noto'g'ri formatda.")
    r = get(conn, mid)
    need(r["kind"] in ("image", "gif", "video"), 422, "validation", "Savolga faqat rasm, GIF yoki video biriktiriladi.")
    return {"id": r["id"], "kind": r["kind"], "url": r["url"], "alt": r["alt"]}


def dumps_ids(ids) -> str:
    return json.dumps(list(ids))
