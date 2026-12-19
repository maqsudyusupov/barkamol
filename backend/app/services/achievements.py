"""Medallar va yutuqlar. Barcha shartlar FAQAT serverda, bazadagi haqiqiy natijalardan hisoblanadi: klient hech narsani 'yetkaza' olmaydi.

- Har medalning darajalari (1, 2, 3 ... va undan yuqori) chegaralari `thresholds` ro'yxatida; Dasturchi o'zgartiradi (medal_config).
- Daraja ochilganda `student_medals` ga yoziladi va oldingi darajalar tarixda qoladi (hech qachon o'chirilmaydi).
- `on_event` — tranzaksiya ICHIDA chaqiriladi (urinish yakuni, Battle yakuni, do'stlik qabul qilinishi).
"""
import json
import os
from datetime import datetime, timedelta, timezone

from ..db import tx, utcnow
from . import audit, notify, points
from .common import need, today, from_iso

TIERS = ["Boshlovchi", "Bronza", "Kumush", "Oltin", "Platina", "Zumrad", "Yoqut", "Olmos", "Afsonaviy", "Mifik", "GOAT", "Cheksiz"]
MAX_LEVELS = 15

# metric: hisoblash funksiyasi nomi; params: {kalit: (yorliq, standart, min, max)}; desc: {param} bilan to'ldiriladi
CATALOG = [
    dict(code="perfect", title="Mukammal javob", icon="🎯", color="#16a34a", unit="ta test", metric="perfect",
         desc="Kamida {min_questions} savollik testni 100% to'g'ri ishlang. Har takror — keyingi daraja.",
         thresholds=[1, 3, 5, 10, 20, 35, 50, 75, 100, 150], params={"min_questions": ("Eng kam savol soni", 5, 1, 100)}),
    dict(code="mistake_master", title="Xatolar ustasi", icon="🛠️", color="#ea580c", unit="ta xato", metric="mistakes",
         desc="Noto'g'ri javob bergan savollaringizni qayta ishlab, ketma-ket to'g'ri javob bilan tuzating. Har 20 ta tuzatilgan xatoda yangi daraja.",
         thresholds=[20, 40, 60, 80, 100, 120, 140, 160, 180, 200], params={}),
    dict(code="scholar", title="Bilimdon", icon="🧠", color="#7c3aed", unit="ta to'g'ri javob", metric="scholar",
         desc="Testlarda to'plangan umumiy to'g'ri javoblar soni.",
         thresholds=[50, 150, 300, 600, 1000, 2000, 3500, 5000, 7500, 10000], params={}),
    dict(code="tireless", title="Tinimsiz mashq", icon="🔁", color="#0891b2", unit="ta test", metric="tireless",
         desc="Bajarilgan (yakunlangan) testlar soni.",
         thresholds=[1, 5, 10, 25, 50, 100, 200, 350, 500, 1000], params={}),
    dict(code="speedster", title="Tezkor bilimdon", icon="⚡", color="#eab308", unit="ta test", metric="speedster",
         desc="Vaqt cheklangan testni (imtihon yoki topshiriq) kamida {min_pct}% natija bilan, ajratilgan vaqtning {max_time_pct}% ichida topshiring.",
         thresholds=[1, 3, 5, 10, 20, 35, 50, 75, 100, 150],
         params={"min_pct": ("Eng kam natija, %", 80, 1, 100), "max_time_pct": ("Vaqtning ko'pi bilan, %", 70, 5, 100)}),
    dict(code="topic_expert", title="Mavzu mutaxassisi", icon="📚", color="#2563eb", unit="ta test", metric="topic_expert",
         desc="Bitta mavzudan tuzilgan kamida {min_questions} savollik testni 100% to'g'ri ishlang.",
         thresholds=[1, 2, 4, 7, 10, 15, 25, 40, 60, 100], params={"min_questions": ("Eng kam savol soni", 5, 1, 100)}),
    dict(code="exam_champion", title="Imtihon chempioni", icon="🏆", color="#d97706", unit="ta imtihon", metric="exam_champion",
         desc="Imtihon simulyatsiyasini kamida {min_pct}% natija bilan yakunlang.",
         thresholds=[1, 3, 5, 10, 15, 25, 40, 60, 80, 100], params={"min_pct": ("Eng kam natija, %", 90, 1, 100)}),
    dict(code="battle_champion", title="Battle chempioni", icon="⚔️", color="#dc2626", unit="ta g'alaba", metric="battle_champion",
         desc="Kamida {min_players} ishtirokchili Battle'da 1-o'rinni oling.",
         thresholds=[1, 2, 4, 7, 10, 15, 25, 40, 60, 100], params={"min_players": ("Eng kam ishtirokchi", 2, 2, 50)}),
    dict(code="friendly", title="Do'stona", icon="🤝", color="#db2777", unit="ta do'st", metric="friendly",
         desc="Platformada do'stlar orttiring.",
         thresholds=[1, 3, 5, 8, 12, 20, 30, 50, 75, 100], params={}),
    dict(code="active", title="Faol o'quvchi", icon="🔥", color="#f97316", unit="kun", metric="active",
         desc="Dars yoki test bilan shug'ullangan kunlaringiz soni (muntazam qatnashing).",
         thresholds=[3, 7, 14, 30, 50, 75, 100, 150, 200, 365], params={}),
    dict(code="perfect_streak", title="Mukammallik sari", icon="💎", color="#0d9488", unit="ta ketma-ket", metric="perfect_streak",
         desc="Ketma-ket bir nechta testni (kamida {min_questions} savollik) 100% natija bilan yakunlang. Bitta xato seriyani uzadi.",
         thresholds=[2, 3, 4, 5, 7, 10, 15, 20, 30, 50], params={"min_questions": ("Eng kam savol soni", 5, 1, 100)}),
    dict(code="explorer", title="Bilim ovchisi", icon="🧭", color="#4f46e5", unit="% mavzu", metric="explorer",
         desc="Platformadagi barcha mavjud mavzularda test bajaring (kamida {min_answers} ta savolga javob).",
         thresholds=[10, 20, 35, 50, 65, 80, 90, 100], params={"min_answers": ("Mavzuda eng kam javob", 3, 1, 50)}),
    dict(code="comeback", title="Qayta urinish", icon="💪", color="#65a30d", unit="ta test", metric="comeback",
         desc="Avval o'ta olmagan testingizni (bilet, imtihon profili yoki mavzu testi) keyinchalik muvaffaqiyatli topshiring.",
         thresholds=[1, 2, 3, 5, 8, 12, 20, 30, 50, 100], params={}),
    dict(code="top10", title="Top-10", icon="👑", color="#b45309", unit="hafta", metric="top10",
         desc="Umumiy reytingda Top-10 ga kiring. Har bir alohida hafta hisoblanadi.",
         thresholds=[1, 2, 3, 5, 8, 12, 20, 30, 45, 60], params={}),
]
BY_CODE = {c["code"]: c for c in CATALOG}


# ----------------------------------------------------------------- sozlama

def _cfg_row(conn, code):
    return conn.execute("SELECT * FROM medal_config WHERE code=?", (code,)).fetchone()


def config_of(conn, code: str) -> dict:
    cat = BY_CODE[code]
    r = _cfg_row(conn, code)
    th = json.loads(r["thresholds"]) if r and r["thresholds"] else list(cat["thresholds"])
    pr = {k: v[1] for k, v in cat["params"].items()}
    if r and r["params"]:
        pr.update({k: v for k, v in json.loads(r["params"]).items() if k in pr})
    return {"enabled": bool(r["enabled"]) if r else True, "thresholds": th, "params": pr}


def describe(cat: dict, params: dict) -> str:
    return cat["desc"].format(**params)


def list_config(conn) -> list[dict]:
    out = []
    for cat in CATALOG:
        c = config_of(conn, cat["code"])
        out.append({"code": cat["code"], "title": cat["title"], "icon": cat["icon"], "unit": cat["unit"],
                    "description": describe(cat, c["params"]), "enabled": c["enabled"], "thresholds": c["thresholds"],
                    "default_thresholds": cat["thresholds"], "params": c["params"],
                    "param_defs": {k: {"label": v[0], "default": v[1], "min": v[2], "max": v[3]} for k, v in cat["params"].items()}})
    return out


def update_config(conn, actor_id: int, code: str, enabled=None, thresholds=None, params=None, reset=False) -> dict:
    need(code in BY_CODE, 404, "not_found", "Medal topilmadi.")
    cat = BY_CODE[code]
    with tx(conn):
        if reset:
            conn.execute("DELETE FROM medal_config WHERE code=?", (code,))
        else:
            cur = config_of(conn, code)
            if thresholds is not None:
                need(isinstance(thresholds, list) and 1 <= len(thresholds) <= MAX_LEVELS, 422, "validation",
                     f"Daraja chegaralari 1 dan {MAX_LEVELS} tagacha son bo'lishi kerak.")
                need(all(isinstance(x, int) and not isinstance(x, bool) and 1 <= x <= 10_000_000 for x in thresholds), 422, "validation", "Chegaralar butun musbat sonlar bo'lishi kerak.")
                need(all(a < b for a, b in zip(thresholds, thresholds[1:])), 422, "validation", "Chegaralar o'sib borishi kerak (masalan 1, 3, 5, 10).")
                if code == "explorer":
                    need(thresholds[-1] <= 100, 422, "validation", "Bu medal foizda: chegaralar 100 dan oshmasligi kerak.")
                cur["thresholds"] = thresholds
            if params is not None:
                for k, v in params.items():
                    need(k in cat["params"], 422, "validation", f"Noma'lum parametr: {k}.")
                    lo, hi = cat["params"][k][2], cat["params"][k][3]
                    need(isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi, 422, "validation", f"«{cat['params'][k][0]}» {lo} dan {hi} gacha bo'lsin.")
                    cur["params"][k] = v
            if enabled is not None:
                cur["enabled"] = bool(enabled)
            conn.execute("INSERT INTO medal_config(code,enabled,thresholds,params,updated_by,updated_at) VALUES (?,?,?,?,?,?) "
                         "ON CONFLICT(code) DO UPDATE SET enabled=excluded.enabled,thresholds=excluded.thresholds,params=excluded.params,"
                         "updated_by=excluded.updated_by,updated_at=excluded.updated_at",
                         (code, int(cur["enabled"]), json.dumps(cur["thresholds"]), json.dumps(cur["params"]), actor_id, utcnow()))
        audit.log(conn, actor_id, "medal.config", "medal", 0, {"code": code, "reset": reset})
    return next(x for x in list_config(conn) if x["code"] == code)


# ----------------------------------------------------------------- ko'rsatkichlar (hammasi bazadan)

_ATT = "FROM test_attempts a WHERE a.student_id=? AND a.status='scored'"
_ANS = "EXISTS(SELECT 1 FROM attempt_answers x WHERE x.attempt_id=a.id)"


def _m_perfect(conn, sid, p):
    return conn.execute(f"SELECT COUNT(*) {_ATT} AND a.total>=? AND a.score=a.total", (sid, p["min_questions"])).fetchone()[0]


def _m_mistakes(conn, sid, p):
    return conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='mastered'", (sid,)).fetchone()[0]


def _m_scholar(conn, sid, p):
    return conn.execute(f"SELECT COALESCE(SUM(a.score),0) {_ATT}", (sid,)).fetchone()[0]


def _m_tireless(conn, sid, p):
    return conn.execute(f"SELECT COUNT(*) {_ATT} AND {_ANS}", (sid,)).fetchone()[0]


def _m_speedster(conn, sid, p):
    n = 0
    for r in conn.execute(f"SELECT a.started_at,a.submitted_at,a.deadline_at,a.score,a.total {_ATT} AND a.kind IN ('exam','assignment') "
                          "AND a.end_reason='submitted' AND a.deadline_at IS NOT NULL AND a.total>0", (sid,)):
        if r["score"] * 100 < p["min_pct"] * r["total"]:
            continue
        try:
            used = (from_iso(r["submitted_at"]) - from_iso(r["started_at"])).total_seconds()
            allowed = (from_iso(r["deadline_at"]) - from_iso(r["started_at"])).total_seconds()
        except (TypeError, ValueError):
            continue
        if allowed > 0 and used * 100 <= p["max_time_pct"] * allowed:
            n += 1
    return n


def _m_topic_expert(conn, sid, p):
    return conn.execute(
        f"SELECT COUNT(*) {_ATT} AND a.total>=? AND a.score=a.total AND "
        "(SELECT COUNT(DISTINCT q.category_id) FROM attempt_questions aq JOIN questions q ON q.id=aq.question_id WHERE aq.attempt_id=a.id)=1 AND "
        "(SELECT COUNT(*) FROM attempt_questions aq JOIN questions q ON q.id=aq.question_id WHERE aq.attempt_id=a.id AND q.category_id IS NULL)=0",
        (sid, p["min_questions"])).fetchone()[0]


def _m_exam(conn, sid, p):
    return conn.execute(f"SELECT COUNT(*) {_ATT} AND a.kind='exam' AND a.total>0 AND a.score*100>=?*a.total", (sid, p["min_pct"])).fetchone()[0]


def _m_battle(conn, sid, p):
    return conn.execute("SELECT COUNT(*) FROM battle_results r JOIN battles b ON b.id=r.battle_id WHERE r.student_id=? AND r.rank=1 AND b.status='finished' "
                        "AND (SELECT COUNT(*) FROM battle_results r2 WHERE r2.battle_id=r.battle_id)>=?", (sid, p["min_players"])).fetchone()[0]


def friend_ids(conn, sid) -> list[int]:
    return [r[0] for r in conn.execute(
        "SELECT CASE WHEN f.pair_a=? THEN f.pair_b ELSE f.pair_a END FROM friendships f "
        "JOIN users u ON u.id=(CASE WHEN f.pair_a=? THEN f.pair_b ELSE f.pair_a END) "
        "WHERE (f.pair_a=? OR f.pair_b=?) AND f.status='accepted' AND u.status='active'", (sid, sid, sid, sid))]


def _m_friendly(conn, sid, p):
    return len(friend_ids(conn, sid))


def active_days(conn, sid) -> int:
    return conn.execute("SELECT COUNT(*) FROM (SELECT day AS d FROM xp_events WHERE student_id=? AND kind='active' "
                        "UNION SELECT activity_date FROM student_activity_daily WHERE student_id=? "
                        "UNION SELECT substr(completed_at,1,10) FROM lesson_progress WHERE student_id=?)", (sid, sid, sid)).fetchone()[0]


def _m_active(conn, sid, p):
    return active_days(conn, sid)


def _m_streak(conn, sid, p):
    best = run = 0
    for r in conn.execute(f"SELECT a.score,a.total {_ATT} AND a.total>=? ORDER BY COALESCE(a.submitted_at,a.started_at), a.id", (sid, p["min_questions"])):
        run = run + 1 if r["score"] == r["total"] else 0
        best = max(best, run)
    return best


def topics_progress(conn, sid, min_answers=3) -> tuple[int, int]:
    total = conn.execute("SELECT COUNT(DISTINCT category_id) FROM questions WHERE status='published' AND category_id IS NOT NULL").fetchone()[0]
    done = conn.execute("SELECT COUNT(*) FROM (SELECT q.category_id FROM question_attempt_stats s JOIN questions q ON q.id=s.question_id "
                        "WHERE s.student_id=? AND q.category_id IS NOT NULL AND q.status='published' GROUP BY q.category_id HAVING SUM(s.attempts)>=?)",
                        (sid, min_answers)).fetchone()[0]
    return done, total


def _m_explorer(conn, sid, p):
    done, total = topics_progress(conn, sid, p["min_answers"])
    return int(done * 100 / total) if total else 0


def _m_comeback(conn, sid, p):
    return conn.execute(
        "SELECT COUNT(DISTINCT tgt) FROM (SELECT COALESCE('t'||p.test_id,'k'||p.ticket_id,'p'||p.exam_profile_id) AS tgt, p.id AS pid, p.student_id AS sid "
        "FROM test_attempts p WHERE p.student_id=? AND p.status='scored' AND p.passed=1) x WHERE tgt IS NOT NULL AND EXISTS("
        "SELECT 1 FROM test_attempts f WHERE f.student_id=x.sid AND f.status='scored' AND f.passed=0 AND f.id<x.pid "
        "AND COALESCE('t'||f.test_id,'k'||f.ticket_id,'p'||f.exam_profile_id)=x.tgt)", (sid,)).fetchone()[0]


def _m_top10(conn, sid, p):
    return conn.execute("SELECT COUNT(*) FROM medal_events WHERE student_id=? AND kind='top10'", (sid,)).fetchone()[0]


METRICS = {"perfect": _m_perfect, "mistakes": _m_mistakes, "scholar": _m_scholar, "tireless": _m_tireless, "speedster": _m_speedster,
           "topic_expert": _m_topic_expert, "exam_champion": _m_exam, "battle_champion": _m_battle, "friendly": _m_friendly,
           "active": _m_active, "perfect_streak": _m_streak, "explorer": _m_explorer, "comeback": _m_comeback, "top10": _m_top10}


def value_of(conn, sid: int, code: str, params: dict | None = None) -> int:
    cat = BY_CODE[code]
    params = params if params is not None else config_of(conn, code)["params"]
    return int(METRICS[cat["metric"]](conn, sid, params))


# ----------------------------------------------------------------- daraja

def level_for(value: int, thresholds: list[int]) -> int:
    return sum(1 for t in thresholds if value >= t)


def tier_name(level: int) -> str:
    return TIERS[level] if level < len(TIERS) else "Cheksiz"


def tier_of(level: int) -> str:
    """1-daraja Bronza, 2 Kumush ... (0 = hali olinmagan)."""
    return TIERS[min(level, len(TIERS) - 1)] if level > 0 else ""


def _stored_levels(conn, sid) -> dict[str, list]:
    out: dict[str, list] = {}
    for r in conn.execute("SELECT code,level,value_at_award,awarded_at FROM student_medals WHERE student_id=? ORDER BY code,level", (sid,)):
        out.setdefault(r["code"], []).append(dict(r))
    return out


def evaluate(conn, sid: int, notify_new: bool = True, only=None) -> list[dict]:
    """Medallarni qayta hisoblaydi va yangi darajalarni beradi. Tranzaksiya ichida chaqiriladi. Qaytaradi: yangi olingan [{code, level}]."""
    ok = conn.execute("SELECT 1 FROM students s JOIN users u ON u.id=s.user_id WHERE s.user_id=? AND u.status='active'", (sid,)).fetchone()
    if not ok:
        return []
    stored = _stored_levels(conn, sid)
    new = []
    now = utcnow()
    for cat in CATALOG:
        code = cat["code"]
        if only and code not in only:
            continue
        cfg = config_of(conn, code)
        if not cfg["enabled"]:
            continue
        value = value_of(conn, sid, code, cfg["params"])
        have = max((x["level"] for x in stored.get(code, [])), default=0)
        want = level_for(value, cfg["thresholds"])
        for lv in range(have + 1, want + 1):
            conn.execute("INSERT OR IGNORE INTO student_medals(student_id,code,level,value_at_award,awarded_at) VALUES (?,?,?,?,?)", (sid, code, lv, value, now))
        if want > have:
            new.append({"code": code, "level": want, "from": have})
    if new and notify_new:
        for n in new:
            cat = BY_CODE[n["code"]]
            when = "yangi medal" if n["from"] == 0 else "medal darajasi oshdi"
            notify.push(conn, [sid], f"{cat['icon']} {cat['title']}: {n['level']}-daraja ({tier_of(n['level'])})",
                        f"Zo'r-ku, {when}! 🔥 Profilingizdagi «Medallar» bo'limida ko'ring.")
    return new


def ensure_init(conn, sid: int) -> None:
    """Birinchi marta: oldingi natijalar uchun medallarni jimgina (bildirishnomasiz) beradi."""
    if conn.execute("SELECT 1 FROM medal_init WHERE student_id=?", (sid,)).fetchone():
        return
    evaluate(conn, sid, notify_new=False)
    _record_top10(conn)
    conn.execute("INSERT OR IGNORE INTO medal_init(student_id,created_at) VALUES (?,?)", (sid, utcnow()))


# ----------------------------------------------------------------- Top-10 (haftalik)

_top_cache: dict = {}


def _week_key() -> str:
    y, w, _ = datetime.now(timezone(timedelta(hours=5))).isocalendar()
    return f"{y}-W{w:02d}"


def _db_key(conn) -> str:
    try:
        return next(r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main") or "mem"
    except StopIteration:
        return "mem"


def top10_ids(conn) -> list[int]:
    ids = points.student_ids(conn, "all")
    rt = points.ratings(conn, ids)
    ranked = sorted((s for s in ids if rt.get(s, {}).get("score", 0) > 0), key=lambda s: -rt[s]["score"])
    return ranked[:10]


def _record_top10(conn, force=False) -> list[int]:
    """Hozir umumiy reytingda Top-10 dagilarni shu hafta uchun belgilaydi (throttle: 60 soniya) va yangilarining medalini tekshiradi."""
    key = (_db_key(conn), _week_key())
    import time
    now = time.monotonic()
    if not force and key in _top_cache and now - _top_cache[key] < 60:
        return []
    _top_cache[key] = now
    added = []
    for sid in top10_ids(conn):
        if conn.execute("INSERT OR IGNORE INTO medal_events(student_id,kind,ref,created_at) VALUES (?,?,?,?)", (sid, "top10", key[1], utcnow())).rowcount:
            added.append(sid)
    for sid in added:
        if conn.execute("SELECT 1 FROM medal_init WHERE student_id=?", (sid,)).fetchone():
            evaluate(conn, sid, only={"top10"})
    return added


# ----------------------------------------------------------------- hodisalar (boshqa servislar chaqiradi)

def on_event(conn, student_id: int, top10: bool = True) -> list[dict]:
    """Urinish/Battle yakunlanganda (tranzaksiya ichida). Xato medal tizimida bo'lsa ham asosiy jarayon buzilmasin."""
    try:
        ensure_init(conn, student_id)
        new = evaluate(conn, student_id)
        if top10:
            _record_top10(conn)
        return new
    except Exception:   # medal — qo'shimcha funksiya: urinish natijasi saqlanishi muhimroq
        import logging
        logging.getLogger("barkamol").exception("medal hisoblashda xato")
        return []


def recalc_all(conn, actor_id: int) -> dict:
    """Dasturchi: hammaning medallarini qayta hisoblash (bildirishnomasiz)."""
    ids = [r[0] for r in conn.execute("SELECT s.user_id FROM students s JOIN users u ON u.id=s.user_id WHERE u.status='active'")]
    given = 0
    with tx(conn):
        _record_top10(conn, force=True)
        for sid in ids:
            given += len(evaluate(conn, sid, notify_new=False))
            conn.execute("INSERT OR IGNORE INTO medal_init(student_id,created_at) VALUES (?,?)", (sid, utcnow()))
        audit.log(conn, actor_id, "medal.recalc", "medal", 0, {"students": len(ids), "given": given})
    return {"students": len(ids), "given": given}


# ----------------------------------------------------------------- ko'rinish

def _view(conn, cat, cfg, stored_rows, value, with_progress: bool) -> dict:
    th = cfg["thresholds"]
    level = max((x["level"] for x in stored_rows), default=0)
    nxt = th[level] if level < len(th) else None
    prev = th[level - 1] if level > 0 and level <= len(th) else 0
    d = {"code": cat["code"], "title": cat["title"], "icon": cat["icon"], "color": cat["color"], "unit": cat["unit"],
         "description": describe(cat, cfg["params"]), "level": level, "tier": tier_of(level), "earned": level > 0,
         "max_level": len(th), "thresholds": th, "enabled": cfg["enabled"],
         "awarded_at": stored_rows[-1]["awarded_at"] if stored_rows else None,
         "history": [{"level": x["level"], "tier": tier_of(x["level"]), "awarded_at": x["awarded_at"]} for x in stored_rows]}
    if with_progress:
        d.update({"value": value, "next_at": nxt, "remaining": max(0, nxt - value) if nxt is not None else 0,
                  "progress_pct": 100 if nxt is None else max(0, min(100, int((value - prev) * 100 / (nxt - prev)))) if nxt > prev else 0,
                  "first_threshold": th[0] if th else None})
    return d


def medals_of(conn, sid: int, with_progress: bool = True) -> list[dict]:
    stored = _stored_levels(conn, sid)
    out = []
    for cat in CATALOG:
        cfg = config_of(conn, cat["code"])
        if not cfg["enabled"]:
            continue
        value = value_of(conn, sid, cat["code"], cfg["params"]) if with_progress else 0
        out.append(_view(conn, cat, cfg, stored.get(cat["code"], []), value, with_progress))
    return out


def my_medals(conn, sid: int) -> dict:
    with tx(conn):
        ensure_init(conn, sid)
        evaluate(conn, sid)         # kutilmagan holatlar uchun (masalan, Dasturchi chegarani o'zgartirgan)
    items = medals_of(conn, sid, True)
    return {"items": items, "earned": sum(1 for m in items if m["earned"]), "total": len(items),
            "levels_total": sum(m["level"] for m in items)}


def summary_of(conn, sid: int) -> dict:
    """Boshqalarga ko'rinadigan medallar: daraja va tavsif bor, progress yo'q."""
    items = medals_of(conn, sid, False)
    return {"items": items, "earned": sum(1 for m in items if m["earned"]), "total": len(items), "levels_total": sum(m["level"] for m in items)}


def recent(conn, sid: int, limit: int = 5) -> list[dict]:
    out = []
    for r in conn.execute("SELECT code,level,awarded_at FROM student_medals WHERE student_id=? ORDER BY awarded_at DESC, level DESC LIMIT ?", (sid, limit)):
        cat = BY_CODE.get(r["code"])
        if cat:
            out.append({"code": r["code"], "title": cat["title"], "icon": cat["icon"], "color": cat["color"], "level": r["level"], "tier": tier_of(r["level"]), "awarded_at": r["awarded_at"]})
    return out
