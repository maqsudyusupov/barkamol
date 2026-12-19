"""Blok muharriri (Notion uslubi): dars/material ketma-ket bloklardan iborat.

Blok — {type, text?, checked?, media_id?, caption?, body?}. Matn faqat INLINE teglar (b, i, u, br, span.rt-*) bilan,
richtext allowlist orqali tozalanadi. Media bloklari mavjud media_id talab qiladi (turi tekshiriladi), izoh — oddiy matn.
Bazada JSON sifatida saqlanadi; media `media_links` ga ham yoziladi (keraksiz fayllarni tozalash to'g'ri ishlashi uchun).
"""
import html
import json
import re

from . import media as media_svc
from . import richtext
from .common import need

MAX_BLOCKS, MAX_JSON, MAX_TEXT, MAX_CAPTION = 300, 400_000, 8_000, 300
TEXT_TYPES = {"paragraph", "h1", "h2", "h3", "bullet", "number", "todo", "quote", "callout", "toggle"}
MEDIA_TYPES = {"image": ("image", "gif"), "video": ("video",), "file": ("pdf",)}
OTHER = {"divider", "code", "link"}
ALL = TEXT_TYPES | set(MEDIA_TYPES) | OTHER
_TAG = re.compile(r"<[^>]+>")


def _inline(s) -> str:
    """Faqat inline: richtext tozalovchisi, so'ng blok teglari (p, h*, li...) olib tashlanadi."""
    s = s if isinstance(s, str) else ""
    need(len(s) <= MAX_TEXT, 422, "validation", "Blok matni juda uzun.")
    clean = richtext.prepare(richtext.MARK + s)[len(richtext.MARK):]
    clean = re.sub(r"</(p|h[1-3]|li|blockquote)>", "<br>", clean)
    clean = re.sub(r"<(?!/?(?:b|strong|i|em|u|span|br)\b)[^>]*>", "", clean)
    return re.sub(r"(<br>)+$", "", clean)


def _plain_of(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", s or ""))).strip()


def prepare(conn, blocks) -> tuple[str, str, list[int]]:
    """(json, oddiy_matn, media_idlar). Noto'g'ri blok -> 422."""
    need(isinstance(blocks, list), 422, "validation", "Bloklar ro'yxat bo'lishi kerak.")
    need(len(blocks) <= MAX_BLOCKS, 422, "validation", f"Ko'pi bilan {MAX_BLOCKS} ta blok bo'lishi mumkin.")
    out, plain, ids = [], [], []
    for b in blocks:
        need(isinstance(b, dict) and b.get("type") in ALL, 422, "validation", "Noma'lum blok turi.")
        t = b["type"]
        item: dict = {"type": t}
        if t in TEXT_TYPES:
            item["text"] = _inline(b.get("text"))
            plain.append(_plain_of(item["text"]))
            if t == "number" and isinstance(b.get("start"), int) and not isinstance(b.get("start"), bool) and 1 <= b["start"] <= 99999:
                item["start"] = b["start"]       # ro'yxat shu raqamdan boshlanadi (masalan, 83.)
            if t == "todo":
                item["checked"] = bool(b.get("checked"))
            if t == "toggle":
                item["body"] = _inline(b.get("body"))
                plain.append(_plain_of(item["body"]))
        elif t == "code":
            code = b.get("text") if isinstance(b.get("text"), str) else ""
            need(len(code) <= MAX_TEXT, 422, "validation", "Kod bloki juda uzun.")
            item["text"] = code
            plain.append(code)
        elif t == "link":
            url = (b.get("url") or "").strip() if isinstance(b.get("url"), str) else ""
            need(re.match(r"^(https?://[^\s<>\"']+|tel:\+?[\d\s-]{5,20}|mailto:[^\s<>\"']+)$", url) and len(url) <= 500,
                 422, "validation", "Havola https:// bilan boshlanishi kerak.")
            label = b.get("text") if isinstance(b.get("text"), str) else ""
            item.update(text=label.strip()[:200], url=url)
            plain.append(item["text"])
        elif t in MEDIA_TYPES:
            mid = b.get("media_id")
            need(isinstance(mid, int) and not isinstance(mid, bool), 422, "validation", "Media bloki fayl talab qiladi.")
            need(conn.execute("SELECT 1 FROM media_assets WHERE id=?", (mid,)).fetchone(), 422, "validation", f"Fayl #{mid} topilmadi.")
            m = media_svc.get(conn, mid)
            need(m["kind"] in MEDIA_TYPES[t], 422, "validation", "Blok turi fayl turiga mos emas.")
            cap = b.get("caption") if isinstance(b.get("caption"), str) else ""
            item.update(media_id=mid, caption=cap.strip()[:MAX_CAPTION])
            plain.append(item["caption"])
            if mid not in ids:
                ids.append(mid)
        out.append(item)
    raw = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    need(len(raw) <= MAX_JSON, 422, "validation", "Kontent juda katta.")
    return raw, " ".join(p for p in plain if p), ids


def present(conn, raw) -> list[dict]:
    """O'qish uchun: media bloklariga havola qo'shiladi; o'chib ketgan media bloki tashlanadi."""
    try:
        items = json.loads(raw or "[]")
    except ValueError:
        return []
    out = []
    for b in items:
        if b.get("media_id") is not None:
            r = media_svc.refs(conn, [b["media_id"]])
            if not r:
                continue
            b = {**b, "media": r[0]}
        out.append(b)
    return out


def present_row(conn, d: dict, owner_type: str, owner_id: int) -> dict:
    """Dars/material qatorini javobga aylantiradi: bloklar bo'lsa body_format='blocks' (media bloklar ichida), aks holda eski html/matn."""
    raw = d.pop("blocks", None)
    if raw:
        d["body_format"] = "blocks"
        d["body"] = ""
        d["blocks"] = present(conn, raw)
        d["media"] = []
    else:
        richtext.present(d)
        d["media"] = media_svc.links(conn, owner_type, owner_id)
    return d
