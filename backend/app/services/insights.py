"""Ustoz va Boshqaruvchi uchun tahlil: «xavf ostida» o'quvchilar (U-01), guruh issiqlik xaritasi (U-02), ustoz eslatmalari (U-03),
Boshqaruvchi paneli (B-01) va davlat imtihoni natijalari (B-04). Bu yerdagi hech narsa XP/ball hisobiga ta'sir qilmaydi."""
from datetime import date, timedelta

from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit, learning, usage
from .common import check_date, need, page, today
from .teacher_scope import ensure_teacher_group, ensure_teacher_student, teacher_group_ids

MAX_STUDENTS = 300


def _members(conn, group_ids: list[int]) -> list[dict]:
    if not group_ids:
        return []
    m = ",".join("?" * len(group_ids))
    return [dict(r) for r in conn.execute(
        f"SELECT DISTINCT s.user_id AS id,s.first_name,s.last_name,s.course_start_date,g.id AS group_id,g.name AS group_name,u.last_seen_at "
        f"FROM group_members gm JOIN groups g ON g.id=gm.group_id JOIN students s ON s.user_id=gm.student_id JOIN users u ON u.id=s.user_id "
        f"WHERE gm.group_id IN ({m}) AND gm.left_at IS NULL AND u.status='active' AND g.deleted_at IS NULL "
        f"ORDER BY s.last_name,s.first_name LIMIT {MAX_STUDENTS}", group_ids)]


# ------------------------------------------------------------------ U-01
def at_risk(conn, group_ids: list[int]) -> dict:
    """Har bir o'quvchi uchun belgilar: faolsizlik, past aniqlik, ko'p faol xato, davomat, yaqin imtihon + past tayyorlik."""
    t = date.fromisoformat(today())
    since14 = (t - timedelta(days=13)).isoformat()
    out = []
    for s in _members(conn, group_ids):
        sid, reasons, pts = s["id"], [], 0
        act = learning._activity(conn, sid, (t - timedelta(days=60)).isoformat())
        active_days = sorted(d for d, (a, _) in act.items() if a > 0)
        if active_days:
            idle = (t - date.fromisoformat(active_days[-1])).days
        else:
            idle = (t - date.fromisoformat((s["last_seen_at"] or utcnow())[:10])).days if s["last_seen_at"] else None
        if idle is None:
            if (t - date.fromisoformat(s["course_start_date"])).days >= 7:   # yangi o'quvchi birinchi haftada «xavf» hisoblanmaydi
                reasons.append("Hali hech narsa yechmagan"); pts += 3
        elif idle >= 5:
            reasons.append(f"{idle} kundan beri faol emas"); pts += 2 if idle >= 10 else 1
        ans = sum(a for d, (a, _) in act.items() if d >= since14)
        cor = sum(c for d, (_, c) in act.items() if d >= since14)
        if ans >= 20 and cor / ans < 0.6:
            reasons.append(f"So'nggi 14 kunda aniqlik {round(100 * cor / ans)}%"); pts += 1
        mk = conn.execute("SELECT COUNT(*) FROM student_mistakes WHERE student_id=? AND status='active'", (sid,)).fetchone()[0]
        if mk >= 15:
            reasons.append(f"{mk} ta faol xato"); pts += 1
        ab = conn.execute("SELECT COUNT(*) FROM attendance WHERE student_id=? AND status='absent' AND lesson_date>=?", (sid, since14)).fetchone()[0]
        if ab >= 2:
            reasons.append(f"2 hafta ichida {ab} marta darsga kelmagan"); pts += 1
        g = conn.execute("SELECT exam_date FROM student_learning_goals WHERE student_id=?", (sid,)).fetchone()
        if g and g["exam_date"]:
            left = (date.fromisoformat(g["exam_date"]) - t).days
            if 0 <= left <= 14:
                score = learning.readiness(conn, sid)["score"]
                if score < 65:
                    reasons.append(f"Imtihonga {left} kun qoldi, tayyorlik {score}/100"); pts += 2
        if reasons:
            out.append({**{k: s[k] for k in ("id", "first_name", "last_name", "group_id", "group_name")},
                        "level": "high" if pts >= 3 else "medium", "points": pts, "reasons": reasons, "idle_days": idle})
    out.sort(key=lambda x: (-x["points"], x["last_name"]))
    return {"items": out, "checked": len(_members(conn, group_ids)), "high": sum(1 for x in out if x["level"] == "high")}


def at_risk_for_teacher(conn, teacher_id: int) -> dict:
    return at_risk(conn, teacher_group_ids(conn, teacher_id))


def at_risk_all(conn, branch_id: int | None = None) -> dict:
    sql, args = "SELECT id FROM groups WHERE status='active' AND deleted_at IS NULL", []
    if branch_id:
        sql += " AND branch_id=?"; args.append(branch_id)
    return at_risk(conn, [r[0] for r in conn.execute(sql, args)])


# ------------------------------------------------------------------ U-02
def heatmap(conn, group_id: int) -> dict:
    """Qatorlar — o'quvchilar, ustunlar — mavzular; katak — aniqlik % (kamida 3 javob bo'lsa)."""
    members = _members(conn, [group_id])
    ids = [m["id"] for m in members]
    if not ids:
        return {"topics": [], "students": []}
    ph = ",".join("?" * len(ids))
    cells: dict[int, dict] = {}
    topic_names: dict = {}
    for r in conn.execute(
            f"SELECT ta.student_id,q.category_id,COALESCE(c.name,'Toifasiz') AS topic,COUNT(*) n,SUM(aa.is_correct) ok "
            f"FROM attempt_answers aa JOIN test_attempts ta ON ta.id=aa.attempt_id JOIN questions q ON q.id=aa.question_id "
            f"LEFT JOIN question_categories c ON c.id=q.category_id WHERE ta.student_id IN ({ph}) GROUP BY ta.student_id,q.category_id", ids):
        topic_names[r["category_id"]] = r["topic"]
        cells.setdefault(r["student_id"], {})[r["category_id"]] = {"n": r["n"], "acc": round(100 * r["ok"] / r["n"]) if r["n"] >= 3 else None}
    # ustunlar: eng ko'p javob berilgan 12 mavzu
    volume: dict = {}
    for row in cells.values():
        for cid, v in row.items():
            volume[cid] = volume.get(cid, 0) + v["n"]
    cols = sorted(volume, key=lambda c: -volume[c])[:12]
    return {"topics": [{"id": c, "name": topic_names[c]} for c in cols],
            "students": [{"id": m["id"], "name": f"{m['last_name']} {m['first_name']}",
                          "cells": [cells.get(m["id"], {}).get(c) for c in cols]} for m in members]}


# ------------------------------------------------------------------ U-03
def list_notes(conn, student_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT n.id,n.body,n.pinned,n.created_at,n.updated_at,n.author_id,COALESCE(t.first_name||' '||t.last_name,u.username) AS author "
        "FROM teacher_notes n JOIN users u ON u.id=n.author_id LEFT JOIN teachers t ON t.user_id=n.author_id "
        "WHERE n.student_id=? ORDER BY n.pinned DESC,n.id DESC LIMIT 100", (student_id,))]


def add_note(conn, teacher_id: int, student_id: int, body: str, pinned: bool = False) -> dict:
    ensure_teacher_student(conn, teacher_id, student_id)
    body = (body or "").strip()
    need(1 <= len(body) <= 2000, 422, "validation", "Eslatma 1–2000 belgi bo'lishi kerak.")
    now = utcnow()
    with tx(conn):
        cur = conn.execute("INSERT INTO teacher_notes(student_id,author_id,body,pinned,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                           (student_id, teacher_id, body, int(bool(pinned)), now, now))
        audit.log(conn, teacher_id, "note.create", "student", student_id, after={"note_id": cur.lastrowid})
    return {"id": cur.lastrowid}


def _own_note(conn, teacher_id: int, note_id: int):
    r = conn.execute("SELECT * FROM teacher_notes WHERE id=?", (note_id,)).fetchone()
    need(r, 404, "not_found", "Eslatma topilmadi.")
    need(r["author_id"] == teacher_id, 403, "forbidden", "Faqat o'z eslatmangizni o'zgartira olasiz.")
    return r


def update_note(conn, teacher_id: int, note_id: int, body: str | None, pinned: bool | None) -> dict:
    r = _own_note(conn, teacher_id, note_id)
    body = r["body"] if body is None else body.strip()
    need(1 <= len(body) <= 2000, 422, "validation", "Eslatma 1–2000 belgi bo'lishi kerak.")
    with tx(conn):
        conn.execute("UPDATE teacher_notes SET body=?,pinned=?,updated_at=? WHERE id=?",
                     (body, r["pinned"] if pinned is None else int(bool(pinned)), utcnow(), note_id))
    return {"id": note_id}


def delete_note(conn, teacher_id: int, note_id: int) -> dict:
    _own_note(conn, teacher_id, note_id)
    with tx(conn):
        conn.execute("DELETE FROM teacher_notes WHERE id=?", (note_id,))
        audit.log(conn, teacher_id, "note.delete", "teacher_note", note_id)
    return {"deleted": True}


# ------------------------------------------------------------------ B-04
KINDS, RESULTS = ("theory", "practice"), ("passed", "failed", "absent")


def record_state_exam(conn, actor_id: int, student_id: int, exam_date: str, kind: str, result: str, score=None, note=None) -> dict:
    need(kind in KINDS and result in RESULTS, 422, "validation", "Imtihon turi yoki natijasi noto'g'ri.")
    exam_date = check_date(exam_date, "Imtihon sanasi")
    need(exam_date <= today(), 422, "validation", "Imtihon sanasi kelajakda bo'lishi mumkin emas.")
    need(conn.execute("SELECT 1 FROM students WHERE user_id=?", (student_id,)).fetchone(), 404, "not_found", "O'quvchi topilmadi.")
    if score is not None:
        need(isinstance(score, int) and 0 <= score <= 100, 422, "validation", "Ball 0 dan 100 gacha bo'lishi kerak.")
    note = (note or "").strip()[:500] or None
    with tx(conn):
        n = conn.execute("SELECT COUNT(*) FROM state_exams WHERE student_id=? AND kind=? AND result!='absent'", (student_id, kind)).fetchone()[0]
        cur = conn.execute("INSERT INTO state_exams(student_id,exam_date,kind,result,attempt_no,score,note,recorded_by,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                           (student_id, exam_date, kind, result, n + 1 if result != "absent" else n + 1, score, note, actor_id, utcnow()))
        audit.log(conn, actor_id, "state_exam.record", "student", student_id, after={"date": exam_date, "kind": kind, "result": result})
    return {"id": cur.lastrowid, "attempt_no": n + 1}


def delete_state_exam(conn, actor_id: int, exam_id: int) -> dict:
    need(conn.execute("SELECT 1 FROM state_exams WHERE id=?", (exam_id,)).fetchone(), 404, "not_found", "Yozuv topilmadi.")
    with tx(conn):
        conn.execute("DELETE FROM state_exams WHERE id=?", (exam_id,))
        audit.log(conn, actor_id, "state_exam.delete", "state_exam", exam_id)
    return {"deleted": True}


def list_state_exams(conn, student_id: int | None = None, limit=30, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    sql = ("SELECT e.*,s.first_name,s.last_name FROM state_exams e JOIN students s ON s.user_id=e.student_id")
    args: list = []
    if student_id:
        sql += " WHERE e.student_id=?"; args.append(student_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY e.exam_date DESC,e.id DESC LIMIT ? OFFSET ?", (*args, limit, offset))]


def _rate(p, f):
    return round(100 * p / (p + f)) if (p + f) else None


def state_exam_stats(conn, branch_id: int | None = None) -> dict:
    """Topshirish ko'rsatkichi: umumiy, oy, ustoz va guruh kesimida (kelmaganlar hisobga olinmaydi) + «tayyorlik prognozi»."""
    bj = " JOIN enrollments en ON en.student_id=e.student_id AND en.status='active' AND en.branch_id=?" if branch_id else ""
    ba = [branch_id] if branch_id else []
    base = f"FROM state_exams e{bj}"
    one = lambda sql, *a: conn.execute(sql, a).fetchone()
    tot = one(f"SELECT SUM(e.result='passed'),SUM(e.result='failed'),SUM(e.result='absent') {base} WHERE e.kind='theory'", *ba)
    first = one(f"SELECT SUM(e.result='passed'),SUM(e.result='failed') {base} WHERE e.kind='theory' AND e.attempt_no=1 AND e.result!='absent'", *ba)
    months = [{"month": r["m"], "passed": r["p"], "failed": r["f"], "rate": _rate(r["p"], r["f"])} for r in conn.execute(
        f"SELECT substr(e.exam_date,1,7) m,SUM(e.result='passed') p,SUM(e.result='failed') f {base} WHERE e.kind='theory' GROUP BY m ORDER BY m DESC LIMIT 12", ba)]
    by_group = [{"group": r["name"], "passed": r["p"], "failed": r["f"], "rate": _rate(r["p"], r["f"])} for r in conn.execute(
        f"SELECT g.name,SUM(e.result='passed') p,SUM(e.result='failed') f {base} JOIN group_members gm ON gm.student_id=e.student_id "
        f"JOIN groups g ON g.id=gm.group_id WHERE e.kind='theory' GROUP BY g.id ORDER BY g.name", ba)]
    by_teacher = [{"teacher": r["n"], "passed": r["p"], "failed": r["f"], "rate": _rate(r["p"], r["f"])} for r in conn.execute(
        f"SELECT t.first_name||' '||t.last_name n,SUM(e.result='passed') p,SUM(e.result='failed') f {base} "
        f"JOIN group_members gm ON gm.student_id=e.student_id JOIN teacher_groups tg ON tg.group_id=gm.group_id JOIN teachers t ON t.user_id=tg.teacher_id "
        f"WHERE e.kind='theory' GROUP BY t.user_id ORDER BY t.last_name", ba)]
    # prognoz: imtihon sanasi belgilangan faol o'quvchilarning tayyorlik bahosi
    fc = []
    for r in conn.execute("SELECT g.student_id,g.exam_date,s.first_name,s.last_name FROM student_learning_goals g JOIN students s ON s.user_id=g.student_id "
                          "JOIN users u ON u.id=g.student_id WHERE g.exam_date>=? AND u.status='active' ORDER BY g.exam_date LIMIT 50", (today(),)):
        sc = learning.readiness(conn, r["student_id"])
        fc.append({"student_id": r["student_id"], "name": f"{r['last_name']} {r['first_name']}", "exam_date": r["exam_date"], "readiness": sc["score"],
                   "forecast": "ready" if sc["score"] >= 85 else "risk" if sc["score"] < 65 else "maybe"})
    return {"passed": tot[0] or 0, "failed": tot[1] or 0, "absent": tot[2] or 0, "pass_rate": _rate(tot[0] or 0, tot[1] or 0),
            "first_try_rate": _rate(first[0] or 0, first[1] or 0), "months": months, "by_group": by_group, "by_teacher": by_teacher, "forecast": fc,
            "note": "Bu ma'lumotlar qo'lda kiritiladi; prognoz faqat platformadagi tayyorlik bahosiga tayanadi."}


# ------------------------------------------------------------------ B-01
def founder_overview(conn, branch_id: int | None = None) -> dict:
    """Boshqaruvchi bosh sahifasi: e'tibor talab qiladigan narsalar, 6 oylik tendensiya, filiallar taqqoslashi."""
    from . import finance
    t = date.fromisoformat(today())
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    attention = []
    pend = one("SELECT (SELECT COUNT(*) FROM questions WHERE status='pending') + (SELECT COUNT(*) FROM test_collections WHERE status='pending') + "
               "(SELECT COUNT(*) FROM lessons WHERE status='pending') + (SELECT COUNT(*) FROM materials WHERE status='pending')")
    if pend:
        attention.append({"kind": "approvals", "text": f"{pend} ta kontent tasdiq kutmoqda", "href": "/f/approvals", "count": pend})
    rep = one("SELECT COUNT(*) FROM question_reports WHERE status='open'")
    if rep:
        attention.append({"kind": "reports", "text": f"{rep} ta savol bo'yicha shikoyat ochiq", "href": "/f/reports", "count": rep})
    debt = finance.debtors(conn, branch_id, limit=None)
    old = [d for d in debt if d["days_since"] >= 30]
    if old:
        attention.append({"kind": "debt", "text": f"{len(old)} ta o'quvchi 30+ kundan beri to'lamagan", "href": "/f/finance", "count": len(old)})
    risk = at_risk_all(conn, branch_id)
    if risk["high"]:
        attention.append({"kind": "risk", "text": f"{risk['high']} ta o'quvchi yuqori xavf ostida", "href": "/f/risk", "count": risk["high"]})
    soon = one("SELECT COUNT(*) FROM student_learning_goals g JOIN users u ON u.id=g.student_id WHERE u.status='active' AND g.exam_date BETWEEN ? AND ?",
               t.isoformat(), (t + timedelta(days=7)).isoformat())
    if soon:
        attention.append({"kind": "exams", "text": f"{soon} ta o'quvchining imtihoni 7 kun ichida", "href": "/f/risk", "count": soon})
    # 6 oylik tendensiya
    months = []
    for i in range(5, -1, -1):
        y, m = t.year, t.month - i
        while m <= 0:
            m += 12; y -= 1
        months.append(f"{y:04d}-{m:02d}")
    def per_month(sql):
        d = {r[0]: r[1] for r in conn.execute(sql)}
        return [d.get(m, 0) for m in months]
    since = months[0] + "-01"
    trend = {
        "months": months,
        "new_students": per_month(f"SELECT substr(course_start_date,1,7),COUNT(*) FROM students WHERE course_start_date>='{since}' GROUP BY 1"),
        "income": per_month(f"SELECT substr(received_date,1,7),SUM(amount_uzs) FROM payments WHERE received_date>='{since}' GROUP BY 1"),
        "attempts": per_month(f"SELECT substr(started_at,1,7),COUNT(*) FROM test_attempts WHERE started_at>='{since}' GROUP BY 1"),
        "state_exam_passed": per_month(f"SELECT substr(exam_date,1,7),COUNT(*) FROM state_exams WHERE result='passed' AND exam_date>='{since}' GROUP BY 1"),
    }
    branches = []
    for b in conn.execute("SELECT id,name FROM branches WHERE status='active' ORDER BY name"):
        bid = b["id"]
        branches.append({
            "id": bid, "name": b["name"],
            "students": one("SELECT COUNT(DISTINCT e.student_id) FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.branch_id=? AND e.status='active' AND u.status='active'", bid),
            "groups": one("SELECT COUNT(*) FROM groups WHERE branch_id=? AND status='active' AND deleted_at IS NULL", bid),
            "income_month": one("SELECT COALESCE(SUM(p.amount_uzs),0) FROM payments p JOIN student_contracts c ON c.id=p.contract_id JOIN enrollments e ON e.id=c.enrollment_id "
                                "WHERE e.branch_id=? AND substr(p.received_date,1,7)=?", bid, months[-1]),
            "debt": sum(d["balance_uzs"] for d in finance.debtors(conn, bid, limit=None)),
            "active_week": one("SELECT COUNT(DISTINCT a.student_id) FROM student_activity_daily a JOIN enrollments e ON e.student_id=a.student_id AND e.status='active' "
                               "WHERE e.branch_id=? AND a.activity_date>=? AND a.answered_count>0", bid, (t - timedelta(days=6)).isoformat()),
        })
    return {"attention": attention, "trend": trend, "branches": branches}
