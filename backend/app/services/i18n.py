"""Savol va belgilar tarjimalari: asosiy til — o'zbek (lotin); qo'shimcha tillar: krill (o'zbek kirill) va rus.
Savol kontentida `i18n: {"krill": {"text","options":[..],"explanation"}, "rus": {...}}` ko'rinishida saqlanadi (variantlar asosiy tilning tartibida)."""
from .common import need

LANGS = ("krill", "rus")
LABELS = {"lotin": "O'zbekcha (lotin)", "krill": "Ўзбекча (кирилл)", "rus": "Русский"}


def clean(raw, n_options: int) -> dict:
    """Kiruvchi `i18n` ni tekshiradi. Noma'lum til tashlanadi; variantlar soni asosiy bilan teng bo'lishi shart."""
    if not raw:
        return {}
    need(isinstance(raw, dict), 422, "validation", "Tarjimalar noto'g'ri formatda.")
    out = {}
    for lang in LANGS:
        v = raw.get(lang)
        if not v:
            continue
        need(isinstance(v, dict), 422, "validation", f"Tarjima ({lang}) noto'g'ri formatda.")
        text = str(v.get("text") or "").strip()
        opts = v.get("options")
        need(text, 422, "validation", f"Tarjima ({lang}): savol matni yo'q.")
        need(isinstance(opts, list) and len(opts) == n_options and all(str(o or "").strip() for o in opts), 422, "validation",
             f"Tarjima ({lang}): variantlar soni asosiy til bilan bir xil va bo'sh bo'lmasligi kerak.")
        out[lang] = {"text": text, "options": [str(o).strip() for o in opts], "explanation": str(v.get("explanation") or "").strip()}
    return out


def public(c: dict, reveal: bool) -> dict | None:
    """O'quvchiga: matn va variantlar har doim, izoh faqat javobdan keyin (izoh javobni oshkor qilishi mumkin)."""
    tr = c.get("i18n") or {}
    if not tr:
        return None
    return {lang: ({"text": v["text"], "options": v["options"]} | ({"explanation": v.get("explanation", "")} if reveal else {})) for lang, v in tr.items()}
