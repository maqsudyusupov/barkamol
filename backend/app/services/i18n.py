"""Savolning tarjimalari: content["i18n"] = {"uz-cyrl"|"ru": {"text", "options": {key: matn}, "explanation"}}. Asosiy matn — o'zbek lotin."""


def public(c: dict, reveal: bool) -> dict:
    """Mijozga beriladigan tarjimalar. Izoh javobni oshkor qiladi, shuning uchun faqat reveal=True bo'lsa qo'shiladi."""
    return {lang: {k: v for k, v in t.items() if reveal or k != "explanation"} for lang, t in (c.get("i18n") or {}).items()}


def keep(old: dict, new: dict) -> dict:
    """Tahrirlashda: o'zbekcha matn va variantlar o'zgarmagan bo'lsa tarjima saqlanadi, aks holda eskirgani uchun olib tashlanadi."""
    pairs = lambda c: sorted((o["key"], o["text"]) for o in c["options"])
    if not old.get("i18n") or old["text"] != new["text"] or pairs(old) != pairs(new):
        return new
    same = old.get("explanation", "") == new.get("explanation", "")
    return {**new, "i18n": public(old, same)}
