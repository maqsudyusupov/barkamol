"""O-04: yo'l belgilari flashcard'lari (Leitner qutilari) va mini-test. XP bermaydi."""
import json
import random
from datetime import date, timedelta

from ..db import tx, utcnow
from . import learning
from .common import need, today

BOX_DAYS = (0, 1, 3, 7, 14)   # quti raqami -> keyingi ko'rsatishgacha kun
_rng = random.SystemRandom()


def _published(conn, group_name: str | None = None) -> list[dict]:
    q, a = "SELECT * FROM road_signs WHERE status='published' AND deleted_at IS NULL", []
    if group_name:
        q += " AND group_name=?"; a.append(group_name)
    return [learning._sign_row(conn, r) for r in conn.execute(q + " ORDER BY id", a)]


def deck(conn, student_id: int, group_name: str | None = None, limit: int = 20) -> dict:
    """Bugungi to'plam: avval muddati kelganlar, keyin yangilari."""
    signs = _published(conn, group_name)
    st = {r["sign_id"]: r for r in conn.execute("SELECT * FROM sign_cards WHERE student_id=?", (student_id,))}
    t = today()
    due = [s for s in signs if s["id"] in st and (st[s["id"]]["next_at"] or "") <= t]
    new = [s for s in signs if s["id"] not in st]
    _rng.shuffle(due); _rng.shuffle(new)
    cards = (due + new)[:max(1, min(limit, 50))]
    for c in cards:
        c["box"] = st[c["id"]]["box"] if c["id"] in st else 0
    known = sum(1 for r in st.values() if r["box"] >= 3)
    return {"cards": cards, "due": len(due), "new": len(new), "total": len(signs), "mastered": known}


def rate(conn, student_id: int, sign_id: int, known: bool) -> dict:
    need(conn.execute("SELECT 1 FROM road_signs WHERE id=? AND status='published'", (sign_id,)).fetchone(), 404, "not_found", "Belgi topilmadi.")
    with tx(conn):
        r = conn.execute("SELECT box,seen,known FROM sign_cards WHERE student_id=? AND sign_id=?", (student_id, sign_id)).fetchone()
        box = (r["box"] if r else 0)
        box = min(len(BOX_DAYS) - 1, box + 1) if known else 0
        nxt = (date.fromisoformat(today()) + timedelta(days=BOX_DAYS[box] or 0)).isoformat()
        conn.execute("INSERT INTO sign_cards(student_id,sign_id,box,seen,known,next_at,updated_at) VALUES (?,?,?,?,?,?,?) "
                     "ON CONFLICT(student_id,sign_id) DO UPDATE SET box=excluded.box,seen=seen+1,known=known+?,next_at=excluded.next_at,updated_at=excluded.updated_at",
                     (student_id, sign_id, box, 1, int(known), nxt, utcnow(), int(known)))
    return {"box": box, "next_at": nxt}


def quiz(conn, n: int = 10, group_name: str | None = None) -> dict:
    """Belgi rasmi -> nomini toping. Variantlar odatda bir guruh belgilaridan; to'g'ri javob serverda tekshiriladi."""
    signs = _published(conn, group_name)
    need(len(signs) >= 4, 409, "not_enough", "Mini-test uchun kamida 4 ta nashr qilingan belgi kerak.")
    pool = signs[:]
    _rng.shuffle(pool)
    items = []
    for s in pool[:max(3, min(n, 20))]:
        same = [x for x in signs if x["id"] != s["id"] and x["group_name"] == s["group_name"]]
        _rng.shuffle(same)
        others = [x for x in signs if x["id"] != s["id"] and x not in same]
        _rng.shuffle(others)
        opts = ([s] + (same + others)[:3])
        _rng.shuffle(opts)
        items.append({"sign_id": s["id"], "media": s["media"], "options": [{"id": o["id"], "name": o["name"], "i18n": {k: {"name": v.get("name")} for k, v in (o.get("i18n") or {}).items()} or None} for o in opts]})
    return {"items": items}


def check(conn, sign_id: int, choice_id: int) -> dict:
    r = conn.execute("SELECT * FROM road_signs WHERE id=? AND status='published'", (sign_id,)).fetchone()
    need(r, 404, "not_found", "Belgi topilmadi.")
    return {"correct": choice_id == sign_id, "answer": {"id": r["id"], "name": r["name"], "meaning": r["meaning"], "code": r["code"], "i18n": json.loads(r["i18n"]) if r["i18n"] else None}}
