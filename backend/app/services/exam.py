"""Test / imtihon engine (spetsifikatsiya 6–7, v2.1 1-bo'lim).

Asosiy kafolatlar:
* To'g'ri javob serverda saqlanadi; imtihon davomida klientga umuman yuborilmaydi.
* Savollar, variant tartibi va to'g'ri javob urinish boshida urinishga MUZLATILADI (keyin savol o'zgarsa ham natija buzilmaydi).
* Vaqt server tomonidan nazorat qilinadi (deadline_at). Muddat o'tgach javob qabul qilinmaydi, urinish 'time_expired' bilan yopiladi.
* Bitta o'quvchida bir vaqtda faqat bitta tugallanmagan urinish (partial UNIQUE indeks).
* Imtihon rejimida to'g'ri javob faqat topshirilgandan keyin ko'rsatiladi.
"""
import json
import math
import random
import sqlite3
from datetime import datetime, timedelta, timezone

from ..db import tx, utcnow
from ..errors import ServiceError
from . import achievements, i18n as i18n_svc, learning, points
from .common import from_iso, need, page

_rng = random.SystemRandom()

# Rasmiy imtihon qoidalari (hamma test/imtihon uchun): 20 savol, 25 daqiqa (savol boshiga 75 soniya), 90% (20 tadan 18) bilan o'tiladi,
# har savolga BIR marta javob beriladi va natija izoh bilan darhol ko'rinadi.
EXAM_QUESTIONS, EXAM_SECONDS, PASS_PERCENT = 20, 25 * 60, 90
SECONDS_PER_QUESTION = EXAM_SECONDS // EXAM_QUESTIONS


def sim_rules(conn) -> tuple[int, int, int]:
    """Simulyator/standart qoidalar (T-19): Boshqaruvchi sozlamalaridan; defaultlar yuqoridagi doimiylar bilan bir xil."""
    from . import settings as sysset
    try:
        a = sysset.get_all(conn)
        n, secs, pct = int(a["sim_question_count"]), int(a["sim_duration_seconds"]), int(a["sim_pass_percent"])
    except Exception:
        return EXAM_QUESTIONS, EXAM_SECONDS, PASS_PERCENT
    return n, secs, pct


def default_deadline(now, total: int, conn=None) -> str:
    n, secs, _ = sim_rules(conn) if conn is not None else (EXAM_QUESTIONS, EXAM_SECONDS, PASS_PERCENT)
    return _iso(now + timedelta(seconds=total * max(1, secs // max(1, n))))


def default_pass(total: int, conn=None) -> int:
    pct = sim_rules(conn)[2] if conn is not None else PASS_PERCENT
    return math.ceil(total * pct / 100)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ----------------------------------------------------------------- tanlash va muzlatish

def _pick(conn, count: int, category_ids=None, only_ids=None, exclude_ids=None, exam_safe=False) -> list[int]:
    where, args = ["status='published'", "needs_image=0"], []   # rasmi yuklanmagan (rasmga tayanadigan) savollar tasodifiy tanlovga tushmaydi
    if exam_safe:   # YHQ o'zgarishi sabab qayta ko'rib chiqilayotgan savollar rasmiy simulyatsiyadan chiqariladi
        where.append("review_required=0")
    if category_ids:
        where.append(f"category_id IN ({','.join('?' * len(category_ids))})"); args += list(category_ids)
    if only_ids is not None:
        if not only_ids:
            return []
        where.append(f"id IN ({','.join('?' * len(only_ids))})"); args += list(only_ids)
    if exclude_ids:
        where.append(f"id NOT IN ({','.join('?' * len(exclude_ids))})"); args += list(exclude_ids)
    rows = conn.execute(f"SELECT id FROM questions WHERE {' AND '.join(where)} ORDER BY RANDOM() LIMIT ?", (*args, count)).fetchall()
    return [r[0] for r in rows]


def _select_for_profile(conn, profile) -> list[int]:
    rules = json.loads(profile["selection_rules"] or "{}")
    n = profile["question_count"]
    per = rules.get("per_category")
    ids: list[int] = []
    if per:
        need(sum(int(v) for v in per.values()) == n, 500, "profile_invalid", "Imtihon profili sozlamasi noto'g'ri (kvotalar yig'indisi savollar soniga teng emas).")
        for cat, cnt in per.items():
            got = _pick(conn, int(cnt), category_ids=[int(cat)], exclude_ids=ids, exam_safe=True)
            need(len(got) == int(cnt), 409, "not_enough_questions",
                 f"Savollar bazasida yetarli savol yo'q (toifa #{cat}: kerak {cnt}, mavjud {len(got)}).")
            ids += got
    else:
        ids = _pick(conn, n, category_ids=rules.get("category_ids"), exam_safe=True)
        need(len(ids) == n, 409, "not_enough_questions", f"Savollar bazasida yetarli savol yo'q (kerak: {n}, mavjud: {len(ids)}).")
    _rng.shuffle(ids)
    return ids


def _freeze(conn, attempt_id: int, question_ids: list[int], shuffle_options: bool) -> None:
    for i, qid in enumerate(question_ids, 1):
        q = conn.execute("SELECT content,version,needs_image FROM questions WHERE id=?", (qid,)).fetchone()
        c = json.loads(q["content"])
        c["needs_image"] = bool(q["needs_image"])
        if shuffle_options:
            _rng.shuffle(c["options"])
        conn.execute("INSERT INTO attempt_questions(attempt_id,question_id,order_number,question_version,content) VALUES (?,?,?,?,?)",
                     (attempt_id, qid, i, q["version"], json.dumps(c, ensure_ascii=False)))


# ----------------------------------------------------------------- boshlash

def _student_groups(conn, student_id: int) -> list[int]:
    return [r[0] for r in conn.execute("SELECT group_id FROM group_members WHERE student_id=? AND left_at IS NULL", (student_id,))]


def _assignment_for_student(conn, student_id: int, assignment_id: int):
    a = conn.execute("SELECT * FROM test_assignments WHERE id=?", (assignment_id,)).fetchone()
    need(a, 404, "not_found", "Topshiriq topilmadi.")
    mine = (a["target_type"] == "student" and a["target_id"] == student_id) or \
           (a["target_type"] == "group" and a["target_id"] in _student_groups(conn, student_id))
    need(mine, 404, "not_found", "Topshiriq topilmadi.")   # boshqaning topshirig'i mavjudligini ham oshkor qilmaymiz
    return a


def start_attempt(conn, student_id: int, kind: str, profile_id: int | None = None, test_id: int | None = None,
                  assignment_id: int | None = None, category_ids: list[int] | None = None,
                  count: int | None = None, mistakes_only: bool = False, mode: str | None = None,
                  ticket_id: int | None = None, sign_id: int | None = None, lesson_id: int | None = None,
                  feedback: str | None = None, saved_only: bool = False, review_only: bool = False) -> dict:
    """kind: 'exam' (profil bo'yicha), 'practice' (test yoki tasodifiy/xatolar), 'assignment'."""
    need(kind in ("exam", "practice", "assignment"), 422, "validation", "Noto'g'ri urinish turi.")
    expire_overdue(conn, student_id)
    try:
        with tx(conn):
            cur_att = conn.execute("SELECT id FROM test_attempts WHERE student_id=? AND status='in_progress'", (student_id,)).fetchone()
            if cur_att:
                return {"attempt_id": cur_att[0], "resumed": True}
            st = conn.execute("SELECT u.status FROM users u JOIN students s ON s.user_id=u.id WHERE u.id=?", (student_id,)).fetchone()
            need(st and st["status"] == "active", 403, "forbidden", "Akkaunt faol emas.")
            now = _now()
            exam_profile_id = profile_version = test_ref = assign_ref = None
            label = None
            deadline = pass_score = None
            shuffle = True
            if kind == "exam":
                p = conn.execute("SELECT * FROM exam_profiles WHERE id=?", (profile_id,)).fetchone()
                need(p and p["status"] == "published", 404, "not_found", "Imtihon profili topilmadi.")
                qids = _select_for_profile(conn, p)
                real_kind = p["mode"]
                feedback = "immediate"
                deadline = _iso(now + timedelta(seconds=p["duration_seconds"]))
                pass_score = p["pass_threshold"]
                exam_profile_id, profile_version = p["id"], p["version"]
            elif kind == "assignment":
                a = _assignment_for_student(conn, student_id, assignment_id)
                t = conn.execute("SELECT * FROM test_collections WHERE id=?", (a["test_id"],)).fetchone()
                need(t and t["status"] == "published", 409, "conflict", "Test hozir mavjud emas.")
                need(a["start_at"] <= _iso(now), 409, "not_started", "Topshiriq hali boshlanmagan.")
                need(_iso(now) < a["deadline_at"], 409, "deadline_passed", "Topshiriq muddati tugagan.")
                used = conn.execute("SELECT COUNT(*) FROM test_attempts WHERE student_id=? AND assignment_id=?", (student_id, a["id"])).fetchone()[0]
                need(used < a["attempts_limit"], 409, "attempts_exhausted", "Urinishlar soni tugagan.")
                qids = [r[0] for r in conn.execute("SELECT question_id FROM test_questions WHERE test_id=? ORDER BY position", (t["id"],))]
                bad = conn.execute("SELECT COUNT(*) FROM questions WHERE id IN (%s) AND status!='published'" % ",".join("?" * len(qids)), qids).fetchone()[0] if qids else 0
                need(qids and bad == 0, 409, "conflict", "Testdagi savollar hozir mavjud emas.")
                real_kind, feedback, shuffle = "assignment", "immediate", bool(t["shuffle_options"])
                limit_dt = from_iso(a["deadline_at"])
                own = t["time_limit_seconds"] or len(qids) * max(1, sim_rules(conn)[1] // max(1, sim_rules(conn)[0]))
                deadline = _iso(min(limit_dt, now + timedelta(seconds=own)))
                pass_score = math.ceil(len(qids) * a["pass_percent"] / 100)
                test_ref, assign_ref = t["id"], a["id"]
            else:   # practice (+ bilet, marafon, kunlik, belgi, dars mini-testi)
                real_kind = "practice"
                feedback = "immediate"          # barcha rejimlarda: bir marta javob, darhol natija va izoh
                need(mode in (None, "marathon", "daily", "simulator"), 422, "validation", "Noto'g'ri rejim.")
                if ticket_id:
                    t = conn.execute("SELECT * FROM ticket_sets WHERE id=?", (ticket_id,)).fetchone()
                    need(t and t["status"] == "published", 404, "not_found", "Bilet topilmadi.")
                    qids = [r[0] for r in conn.execute(
                        "SELECT tq.question_id FROM ticket_questions tq JOIN questions q ON q.id=tq.question_id "
                        "WHERE tq.ticket_id=? AND q.status='published' ORDER BY tq.order_number", (ticket_id,))]
                    need(qids, 409, "conflict", "Biletda savol yo'q.")
                    label = "ticket"
                elif sign_id:
                    sg = conn.execute("SELECT id FROM road_signs WHERE id=? AND status='published'", (sign_id,)).fetchone()
                    need(sg, 404, "not_found", "Belgi topilmadi.")
                    qids = [r[0] for r in conn.execute(
                        "SELECT rq.question_id FROM road_sign_questions rq JOIN questions q ON q.id=rq.question_id "
                        "WHERE rq.sign_id=? AND q.status='published'", (sign_id,))]
                    need(qids, 409, "no_questions", "Bu belgi bo'yicha savollar hali biriktirilmagan.")
                    _rng.shuffle(qids)
                    label = "sign"
                elif lesson_id:
                    gids = _student_groups(conn, student_id)
                    l = conn.execute(
                        "SELECT l.mini_test_id FROM lessons l JOIN lesson_assignments la ON la.lesson_id=l.id "
                        f"WHERE l.id=? AND l.status='published' AND la.group_id IN ({','.join('?' * len(gids)) or 'NULL'}) LIMIT 1",
                        (lesson_id, *gids)).fetchone()
                    need(l and l["mini_test_id"], 404, "not_found", "Bu darsda mini-test yo'q.")
                    qids = [r[0] for r in conn.execute(
                        "SELECT tq.question_id FROM test_questions tq JOIN questions q ON q.id=tq.question_id "
                        "WHERE tq.test_id=? AND q.status='published' ORDER BY tq.position", (l["mini_test_id"],))]
                    need(qids, 409, "conflict", "Mini-testda savol yo'q.")
                    label = "lesson_mini"
                elif test_id:
                    t = conn.execute("SELECT * FROM test_collections WHERE id=?", (test_id,)).fetchone()
                    need(t and t["status"] == "published" and t["is_public"] == 1, 404, "not_found", "Test topilmadi.")
                    qids = [r[0] for r in conn.execute(
                        "SELECT tq.question_id FROM test_questions tq JOIN questions q ON q.id=tq.question_id "
                        "WHERE tq.test_id=? AND q.status='published' ORDER BY tq.position", (test_id,))]
                    need(qids, 409, "conflict", "Testda savol yo'q.")
                    shuffle, test_ref = bool(t["shuffle_options"]), t["id"]
                    if t["time_limit_seconds"]:
                        deadline = _iso(now + timedelta(seconds=t["time_limit_seconds"]))
                elif mode == "simulator":       # haqiqiy imtihon: bazadan tasodifiy 20 savol
                    sim_n = sim_rules(conn)[0]
                    qids = _pick(conn, sim_n, exam_safe=True)
                    need(len(qids) == sim_n, 409, "not_enough_questions",
                         f"Imtihon simulyatori uchun bazada kamida {sim_n} ta nashr qilingan savol bo'lishi kerak (hozir: {len(qids)}).")
                    _rng.shuffle(qids)
                    label = "simulator"
                elif mode == "marathon":
                    n = count or 20
                    need(n in (20, 50, 100, 200), 422, "validation", "Marafon 20, 50, 100 yoki 200 savoldan iborat bo'ladi.")
                    qids = _pick(conn, n, category_ids=category_ids)
                    need(len(qids) >= 5, 409, "not_enough_questions", "Marafon uchun savollar yetarli emas.")
                    label = "marathon"
                elif mode == "daily":
                    n = count or learning.get_goals(conn, student_id)["daily_target"]
                    need(isinstance(n, int) and 5 <= n <= 50, 422, "validation", "Kunlik savollar soni 5 dan 50 gacha.")
                    weak = learning.active_mistake_ids(conn, student_id)
                    _rng.shuffle(weak)
                    qids = weak[: n // 2]
                    qids += _pick(conn, n - len(qids), category_ids=category_ids, exclude_ids=qids)
                    need(len(qids) >= 5, 409, "not_enough_questions", "Savollar yetarli emas.")
                    _rng.shuffle(qids)
                    label = "daily"
                else:
                    n = count or 10
                    need(isinstance(n, int) and 5 <= n <= 50, 422, "validation", "Savollar soni 5 dan 50 gacha bo'lishi kerak.")
                    only = None
                    if review_only:
                        only = learning.due_review_ids(conn, student_id)
                        need(only, 409, "no_reviews", "Hozircha takrorlash kerak savol yo'q.")
                    elif saved_only:
                        only = learning.bookmarked_ids(conn, student_id)
                        need(only, 409, "no_saved", "Saqlangan savollaringiz yo'q.")
                    elif mistakes_only:
                        only = learning.active_mistake_ids(conn, student_id)
                        need(only, 409, "no_mistakes", "Faol xato savollaringiz yo'q.")
                    qids = _pick(conn, n, category_ids=category_ids, only_ids=only)
                    need(qids, 409, "not_enough_questions", "Tanlangan shartlar bo'yicha savol topilmadi.")
                    _rng.shuffle(qids)
                    label = "review" if review_only else "saved" if saved_only else "mistakes" if mistakes_only else None
            if deadline is None:
                deadline = default_deadline(now, len(qids), conn)
            if pass_score is None:
                pass_score = default_pass(len(qids), conn)
            c = conn.execute(
                "INSERT INTO test_attempts(student_id,kind,exam_profile_id,profile_version,test_id,assignment_id,feedback_policy,"
                "started_at,deadline_at,pass_score,total,ticket_id,mode_label) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (student_id, real_kind, exam_profile_id, profile_version, test_ref, assign_ref, feedback,
                 _iso(now), deadline, pass_score, len(qids), ticket_id if label == "ticket" else None, label))
            _freeze(conn, c.lastrowid, qids, shuffle)
            return {"attempt_id": c.lastrowid, "resumed": False}
    except sqlite3.IntegrityError:
        raise ServiceError(409, "attempt_in_progress", "Sizda tugallanmagan urinish bor. Avval uni yakunlang.")


# ----------------------------------------------------------------- vaqt va yakunlash

def _finalize(conn, a, reason: str) -> None:
    """Tranzaksiya ichida chaqiriladi. Qayta chaqirilsa zarar yo'q (status tekshiriladi)."""
    if a["status"] != "in_progress":
        return
    score = conn.execute("SELECT COALESCE(SUM(is_correct),0) FROM attempt_answers WHERE attempt_id=?", (a["id"],)).fetchone()[0]
    passed = None if a["pass_score"] is None else int(score >= a["pass_score"])
    if a["feedback_policy"] != "immediate":   # darhol-javob rejimida natija javob berilganda qayd etilgan
        for r in conn.execute("SELECT question_id,is_correct FROM attempt_answers WHERE attempt_id=?", (a["id"],)).fetchall():
            learning.record_result(conn, a["student_id"], r["question_id"], bool(r["is_correct"]))
    when = a["deadline_at"] if reason == "time_expired" and a["deadline_at"] else utcnow()
    conn.execute("UPDATE test_attempts SET status='scored', end_reason=?, submitted_at=?, score=?, passed=? "
                 "WHERE id=? AND status='in_progress'", (reason, when, score, passed, a["id"]))
    points.on_attempt_done(conn, a, score, passed)
    achievements.on_event(conn, a["student_id"])      # medallar (xato bo'lsa natijaga ta'sir qilmaydi)


def expire_overdue(conn, student_id: int | None = None) -> int:
    """Muddati o'tgan urinishlarni yopadi (lazy + fon vazifasi)."""
    now = utcnow()
    sql = "SELECT * FROM test_attempts WHERE status='in_progress' AND deadline_at IS NOT NULL AND deadline_at<=?"
    args: list = [now]
    if student_id:
        sql += " AND student_id=?"; args.append(student_id)
    rows = conn.execute(sql, args).fetchall()
    if not rows:
        return 0
    with tx(conn):
        for r in rows:
            fresh = conn.execute("SELECT * FROM test_attempts WHERE id=?", (r["id"],)).fetchone()
            _finalize(conn, fresh, "time_expired")
    return len(rows)


def _own_attempt(conn, student_id: int, attempt_id: int):
    a = conn.execute("SELECT * FROM test_attempts WHERE id=? AND student_id=?", (attempt_id, student_id)).fetchone()
    need(a, 404, "not_found", "Urinish topilmadi.")
    return a


# ----------------------------------------------------------------- ko'rish

def _remaining(a) -> int | None:
    if not a["deadline_at"]:
        return None
    return max(0, int((from_iso(a["deadline_at"]) - _now()).total_seconds()))


def _public_q(row, answer, reveal: bool) -> dict:
    c = json.loads(row["content"])
    d = {"question_id": row["question_id"], "number": row["order_number"], "text": c["text"], "media": c.get("media"), "needs_image": bool(c.get("needs_image") and not c.get("media")),
         "options": c["options"], "multi": len(c["correct"]) > 1, "flagged": bool(row["flagged"]),
         "i18n": i18n_svc.public(c, bool(reveal and answer)),
         "selected": json.loads(answer["selected"]) if answer else []}
    if reveal and answer:
        d["is_correct"] = bool(answer["is_correct"]); d["correct"] = c["correct"]; d["explanation"] = c.get("explanation", ""); d["option_notes"] = c.get("option_notes") or {}
    return d


def get_attempt(conn, student_id: int, attempt_id: int) -> dict:
    _own_attempt(conn, student_id, attempt_id)
    expire_overdue(conn, student_id)
    a = _own_attempt(conn, student_id, attempt_id)
    if a["status"] == "scored":
        return {"status": "scored", "result": get_result(conn, student_id, attempt_id)}
    answers = {r["question_id"]: r for r in conn.execute("SELECT * FROM attempt_answers WHERE attempt_id=?", (attempt_id,))}
    immediate = a["feedback_policy"] == "immediate"
    qs = [_public_q(r, answers.get(r["question_id"]), immediate)
          for r in conn.execute("SELECT * FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (attempt_id,))]
    return {"status": "in_progress", "id": a["id"], "kind": a["kind"], "mode_label": a["mode_label"], "feedback_policy": a["feedback_policy"],
            "total": a["total"], "answered": len(answers), "remaining_seconds": _remaining(a),
            "deadline_at": a["deadline_at"], "pass_score": a["pass_score"], "questions": qs}


def available_profiles(conn) -> list[dict]:
    """Faqat nashr qilingan profillar."""
    return [dict(r) for r in conn.execute(
        "SELECT id,name,category,mode,question_count,duration_seconds,pass_threshold FROM exam_profiles "
        "WHERE status='published' ORDER BY id")]


def current_attempt(conn, student_id: int) -> dict | None:
    expire_overdue(conn, student_id)
    r = conn.execute("SELECT id FROM test_attempts WHERE student_id=? AND status='in_progress'", (student_id,)).fetchone()
    return {"attempt_id": r[0]} if r else None


# ----------------------------------------------------------------- javob berish

def answer(conn, student_id: int, attempt_id: int, question_id: int, selected: list,
           response_time_ms: int | None = None) -> dict:
    need(isinstance(selected, list), 422, "validation", "Tanlangan javoblar ro'yxat bo'lishi kerak.")
    expired = False
    result: dict = {}
    with tx(conn):
        a = _own_attempt(conn, student_id, attempt_id)
        need(a["status"] == "in_progress", 409, "attempt_closed", "Urinish yakunlangan.")
        if a["deadline_at"] and a["deadline_at"] <= utcnow():
            _finalize(conn, a, "time_expired")
            expired = True
        else:
            aq = conn.execute("SELECT * FROM attempt_questions WHERE attempt_id=? AND question_id=?", (attempt_id, question_id)).fetchone()
            need(aq, 404, "not_found", "Savol bu urinishda yo'q.")
            c = json.loads(aq["content"])
            keys = {o["key"] for o in c["options"]}
            sel = [str(s) for s in selected]
            need(set(sel) <= keys and len(set(sel)) == len(sel), 422, "validation", "Noto'g'ri variant tanlandi.")
            prev = conn.execute("SELECT 1 FROM attempt_answers WHERE attempt_id=? AND question_id=?", (attempt_id, question_id)).fetchone()
            immediate = a["feedback_policy"] == "immediate"
            if immediate:
                need(not prev, 409, "already_answered", "Bu savolga javob berilgan.")
                need(sel, 422, "validation", "Variant tanlanmadi.")
            if not sel:
                conn.execute("DELETE FROM attempt_answers WHERE attempt_id=? AND question_id=?", (attempt_id, question_id))
                result = {"saved": True, "cleared": True}
            else:
                ok = int(set(sel) == set(c["correct"]))
                conn.execute("INSERT INTO attempt_answers(attempt_id,question_id,selected,is_correct,answered_at,response_time_ms) "
                             "VALUES (?,?,?,?,?,?) ON CONFLICT(attempt_id,question_id) DO UPDATE SET selected=excluded.selected,"
                             " is_correct=excluded.is_correct, answered_at=excluded.answered_at, response_time_ms=excluded.response_time_ms",
                             (attempt_id, question_id, json.dumps(sel), ok, utcnow(), response_time_ms))
                result = {"saved": True}
                if immediate:
                    learning.record_result(conn, student_id, question_id, bool(ok))
                    result.update({"is_correct": bool(ok), "correct": c["correct"], "explanation": c.get("explanation", ""), "option_notes": c.get("option_notes") or {}, "i18n": i18n_svc.public(c, True)})
    if expired:
        raise ServiceError(409, "time_expired", "Vaqt tugadi. Urinish avtomatik yakunlandi.")
    return result


def flag_question(conn, student_id: int, attempt_id: int, question_id: int, flagged: bool) -> dict:
    with tx(conn):
        a = _own_attempt(conn, student_id, attempt_id)
        need(a["status"] == "in_progress", 409, "attempt_closed", "Urinish yakunlangan.")
        cur = conn.execute("UPDATE attempt_questions SET flagged=? WHERE attempt_id=? AND question_id=?",
                           (1 if flagged else 0, attempt_id, question_id))
        need(cur.rowcount, 404, "not_found", "Savol bu urinishda yo'q.")
    return {"flagged": flagged}


def submit(conn, student_id: int, attempt_id: int) -> dict:
    """Qayta chaqirilsa (ikki marta bosish) xuddi shu natija qaytadi."""
    with tx(conn):
        a = _own_attempt(conn, student_id, attempt_id)
        if a["status"] == "in_progress":
            reason = "time_expired" if a["deadline_at"] and a["deadline_at"] <= utcnow() else "submitted"
            _finalize(conn, a, reason)
    return get_result(conn, student_id, attempt_id)


# ----------------------------------------------------------------- natija

def result_for(conn, attempt_id: int, include_review: bool = True) -> dict:
    """Ruxsat tekshiruvisiz (chaqiruvchi o'z doirasini tekshiradi)."""
    a = conn.execute("SELECT * FROM test_attempts WHERE id=?", (attempt_id,)).fetchone()
    need(a and a["status"] == "scored", 404, "not_found", "Natija topilmadi.")
    d = {"attempt_id": a["id"], "kind": a["kind"], "mode_label": a["mode_label"], "status": a["status"], "end_reason": a["end_reason"],
         "started_at": a["started_at"], "submitted_at": a["submitted_at"], "score": a["score"], "total": a["total"],
         "pass_score": a["pass_score"], "passed": None if a["passed"] is None else bool(a["passed"]),
         "percent": round(100 * a["score"] / a["total"]) if a["total"] else 0,
         "unanswered": a["total"] - conn.execute("SELECT COUNT(*) FROM attempt_answers WHERE attempt_id=?", (attempt_id,)).fetchone()[0]}
    if include_review:
        answers = {r["question_id"]: r for r in conn.execute("SELECT * FROM attempt_answers WHERE attempt_id=?", (attempt_id,))}
        review = []
        for r in conn.execute("SELECT * FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (attempt_id,)):
            ans = answers.get(r["question_id"])
            c = json.loads(r["content"])
            review.append({"number": r["order_number"], "question_id": r["question_id"], "text": c["text"], "media": c.get("media"), "needs_image": bool(c.get("needs_image") and not c.get("media")),
                           "options": c["options"], "selected": json.loads(ans["selected"]) if ans else [],
                           "correct": c["correct"], "is_correct": bool(ans and ans["is_correct"]),
                           "explanation": c.get("explanation", ""), "option_notes": c.get("option_notes") or {}, "i18n": i18n_svc.public(c, True)})
        d["review"] = review
    return d


def get_result(conn, student_id: int, attempt_id: int) -> dict:
    _own_attempt(conn, student_id, attempt_id)
    return result_for(conn, attempt_id)


def history(conn, student_id: int, limit=20, offset=0) -> list[dict]:
    expire_overdue(conn, student_id)
    limit, offset = page(limit, offset)
    return [dict(r) for r in conn.execute(
        "SELECT id,kind,mode_label,status,end_reason,started_at,submitted_at,score,total,pass_score,passed "
        "FROM test_attempts WHERE student_id=? ORDER BY id DESC LIMIT ? OFFSET ?", (student_id, limit, offset))]


def stats(conn, student_id: int) -> dict:
    t = conn.execute("SELECT COUNT(*) n, COALESCE(AVG(100.0*score/total),0) avg FROM test_attempts WHERE student_id=? AND status='scored'",
                     (student_id,)).fetchone()
    ex = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(passed),0) ok FROM test_attempts WHERE student_id=? AND status='scored' AND kind='exam'",
                      (student_id,)).fetchone()
    weak = [dict(r) for r in conn.execute(
        "SELECT COALESCE(c.name,'Toifasiz') AS category, COUNT(*) AS answered, ROUND(100.0*SUM(aa.is_correct)/COUNT(*)) AS accuracy "
        "FROM attempt_answers aa JOIN test_attempts ta ON ta.id=aa.attempt_id JOIN questions q ON q.id=aa.question_id "
        "LEFT JOIN question_categories c ON c.id=q.category_id WHERE ta.student_id=? "
        "GROUP BY q.category_id HAVING COUNT(*)>=3 ORDER BY accuracy ASC LIMIT 5", (student_id,))]
    last = [dict(r) for r in conn.execute(
        "SELECT id,kind,mode_label,score,total,passed,submitted_at FROM test_attempts WHERE student_id=? AND status='scored' "
        "ORDER BY id DESC LIMIT 10", (student_id,))]
    mistakes = conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='active'", (student_id,)).fetchone()[0]
    return {"attempts": t["n"], "average_percent": round(t["avg"]), "exams": ex["n"], "exams_passed": ex["ok"],
            "weak_categories": weak, "last_attempts": last, "mistake_questions": mistakes}
