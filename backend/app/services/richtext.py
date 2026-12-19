"""Boy matn (dars/material): Word'ga o'xshash asosiy formatlash — qalin, kursiv, tagiga chizilgan, rang, sarlavha, o'lcham, ro'yxat.

Xavfsizlik: matn serverda ruxsat etilgan teglar ro'yxati (allowlist) bo'yicha tozalanadi. Uslub (style) atributi YO'Q — rang va o'lcham
faqat tayyor CSS sinflari (rt-c-*, rt-s-*) orqali beriladi (CSP inline-style'ni bloklaydi). Boshqa hamma narsa (script, on*, havola, rasm) olib tashlanadi.
Boy matn bazada `<!--rt-->` belgisi bilan boshlanadi; belgisiz matn — oddiy matn (eski ma'lumotlar o'zgarmaydi).
"""
import html
import re
from html.parser import HTMLParser

MARK = "<!--rt-->"
COLORS = {"red", "orange", "green", "blue", "purple", "gray"}
SIZES = {"sm", "lg", "xl"}
TAGS = {"p", "br", "b", "strong", "i", "em", "u", "h1", "h2", "h3", "ul", "ol", "li", "span", "blockquote"}
ALIAS = {"div": "p", "s": None, "strike": None}
VOID = {"br"}
SKIP = {"script", "style", "iframe", "object", "embed", "template", "noscript"}
MAX_LEN = 60_000
_CLASS = re.compile(r"^rt-(c-(%s)|s-(%s))$" % ("|".join(COLORS), "|".join(SIZES)))


class _Clean(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        tag = ALIAS.get(tag, tag)
        if tag not in TAGS:
            return
        if tag in VOID:
            self.out.append("<br>")
            return
        cls = ""
        if tag == "span":
            keep = [c for c in (dict(attrs).get("class") or "").split() if _CLASS.match(c)]
            if not keep:
                return
            cls = f' class="{" ".join(keep)}"'
        self.out.append(f"<{tag}{cls}>")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        tag = ALIAS.get(tag, tag)
        if tag in self.stack:
            while self.stack:
                t = self.stack.pop()
                self.out.append(f"</{t}>")
                if t == tag:
                    break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def close(self):
        super().close()
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")


def is_rich(body) -> bool:
    return isinstance(body, str) and body.startswith(MARK)


def plain_text(body: str) -> str:
    """Boy matndan oddiy matn (bo'shligini tekshirish va qidiruv uchun)."""
    if not is_rich(body):
        return body or ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body[len(MARK):]))).strip()


def prepare(body):
    """Saqlashdan oldin: boy matn bo'lsa tozalaydi, bo'lmasa o'zgartirmaydi."""
    if not is_rich(body):
        return body
    raw = body[len(MARK):]
    if len(raw) > MAX_LEN:
        from ..errors import ServiceError
        raise ServiceError(422, "validation", "Matn juda uzun.")
    p = _Clean()
    p.feed(raw)
    p.close()
    return MARK + "".join(p.out)


def present(d: dict) -> dict:
    """Javob uchun: body belgisiz va body_format bilan."""
    b = d.get("body")
    d["body_format"] = "html" if is_rich(b) else "text"
    if is_rich(b):
        d["body"] = b[len(MARK):]
    return d
