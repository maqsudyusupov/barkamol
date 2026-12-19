"""Ustoz: faqat o'z guruhlari — o'quvchilar, davomat, natijalar."""
import json

from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit, exam, learning, points, timespent, usage
from . import student as student_svc
from . import settings as sysset
from .common import check_date, from_iso, need, today
from .teacher_scope import ensure_teacher_group, ensure_teacher_student, teacher_group_ids

STATUSES = ("present", "absent", "late", "excused")


def my_groups(conn, teacher_id: int) -> list[dict]:
    gids = teacher_group_ids(conn, teacher_id)
    if not gids:
        return []
    q = ("SELECT g.id,g.name,b.name AS branch_name,c.name AS course_name,"
         " (SELECT COUNT(*) FROM group_members m WHERE m.group_id=g.id AND m.left_at IS NULL) AS members "
         f"FROM groups g JOIN branches b ON b.id=g.branch_id LEFT JOIN courses c ON c.id=g.course_id WHERE g.deleted_at IS NULL AND g.id IN ({','.join('?' * len(gids))}) ORDER BY g.id")
    return [dict(r) for r in conn.execute(q, gids)]


def group_students(conn, teacher_id: int, group_id: int) -> list[dict]:
    ensure_teacher_group(conn, teacher_id, group_id)
    rows = [dict(r) for r in conn.execute(
        "SELECT s.user_id AS id,u.username,s.first_name,s.last_name,s.phone,s.course_start_date,u.status,u.last_seen_at,"
        "EXISTS(SELECT 1 FROM user_sessions x WHERE x.user_id=u.id AND x.revoked_at IS NULL AND x.last_seen_at>?) AS online "
        "FROM group_members m JOIN students s ON s.user_id=m.student_id JOIN users u ON u.id=s.user_id "
        "WHERE m.group_id=? AND m.left_at IS NULL ORDER BY s.last_name,s.first_name", (usage.online_cutoff(), group_id))]
    for r in rows:
        r["online"] = bool(r["online"])
    ids = [r["id"] for r in rows]
    if not ids:
        return rows
    marks = ",".join("?" * len(ids))
    last = {r["student_id"]: {"score": r["score"], "total": r["total"], "passed": r["passed"]} for r in conn.execute(
        f"SELECT a.student_id,a.score,a.total,a.passed FROM test_attempts a JOIN (SELECT student_id,MAX(id) mid FROM test_attempts "
        f"WHERE status='scored' AND student_id IN ({marks}) GROUP BY student_id) x ON x.mid=a.id", ids)}
    att = {r["student_id"]: r for r in conn.execute(
        f"SELECT student_id, COUNT(*) n, SUM(status IN ('present','late')) ok FROM attendance WHERE group_id=? AND student_id IN ({marks}) GROUP BY student_id", [group_id, *ids])}
    spent = timespent.many(conn, ids)
    for d in rows:
        d["last_result"] = last.get(d["id"])
        a = att.get(d["id"])
        d["attendance_percent"] = round(100 * (a["ok"] or 0) / a["n"]) if a and a["n"] else None
        d["time_spent"] = spent[d["id"]]
    return rows


def group_results(conn, teacher_id: int, group_id: int, limit: int = 50) -> list[dict]:
    ensure_teacher_group(conn, teacher_id, group_id)
    return [dict(r) for r in conn.execute(
        "SELECT ta.id,s.user_id AS student_id,s.first_name,s.last_name,ta.kind,ta.score,ta.total,ta.passed,ta.submitted_at,t.title AS test_title "
        "FROM test_attempts ta JOIN students s ON s.user_id=ta.student_id "
        "JOIN group_members m ON m.student_id=ta.student_id AND m.group_id=? AND m.left_at IS NULL "
        "LEFT JOIN test_collections t ON t.id=ta.test_id WHERE ta.status='scored' ORDER BY ta.id DESC LIMIT ?",
        (group_id, max(1, min(limit, 200))))]


def student_overview(conn, teacher_id: int, student_id: int) -> dict:
    ensure_teacher_student(conn, teacher_id, student_id)
    s = conn.execute("SELECT s.first_name,s.last_name,s.phone,s.course_start_date,u.last_seen_at,"
                     "EXISTS(SELECT 1 FROM user_sessions x WHERE x.user_id=u.id AND x.revoked_at IS NULL AND x.last_seen_at>?) AS online "
                     "FROM students s JOIN users u ON u.id=s.user_id WHERE s.user_id=?", (usage.online_cutoff(), student_id)).fetchone()
    groups = [dict(r) for r in conn.execute(
        "SELECT g.id,g.name FROM group_members m JOIN groups g ON g.id=m.group_id WHERE m.student_id=? AND m.left_at IS NULL", (student_id,))]
    att = student_svc.attendance(conn, student_id)
    mk = learning.mistakes(conn, student_id, "active", 100, 0)
    return {"student": {**dict(s), "online": bool(s["online"])}, "stats": exam.stats(conn, student_id), "history": exam.history(conn, student_id, 20, 0),
            "groups": groups, "attendance": att, "mistakes": mk["items"], "mistakes_active": mk["active"], "mistakes_mastered": mk["mastered"],
            "topics": learning.topic_stats(conn, student_id), "points": {"week": points.points_of(conn, student_id, "week"), "all": points.points_of(conn, student_id, "all")},
            "streak": learning.streak(conn, student_id), "time_spent": timespent.of(conn, student_id)}


def group_mistakes(conn, teacher_id: int, group_id: int, limit: int = 20) -> dict:
    """Guruh bo'yicha xatolar: eng ko'p xato qilingan savollar va har bir o'quvchining faol xatolari soni."""
    ensure_teacher_group(conn, teacher_id, group_id)
    members = "SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL"
    top = []
    for r in conn.execute(
            f"SELECT m.question_id,COUNT(*) AS students,SUM(m.wrong_count) AS wrongs,q.content,COALESCE(c.name,'Toifasiz') AS topic "
            f"FROM student_mistakes m JOIN questions q ON q.id=m.question_id LEFT JOIN question_categories c ON c.id=q.category_id "
            f"WHERE m.status='active' AND m.student_id IN ({members}) GROUP BY m.question_id ORDER BY students DESC, wrongs DESC LIMIT ?",
            (group_id, max(1, min(limit, 100)))):
        top.append({"question_id": r["question_id"], "text": json.loads(r["content"])["text"], "topic": r["topic"], "students": r["students"], "wrongs": r["wrongs"]})
    per = [dict(r) for r in conn.execute(
        f"SELECT s.user_id AS id,s.first_name,s.last_name,"
        f" (SELECT COUNT(*) FROM student_mistakes x WHERE x.student_id=s.user_id AND x.status='active') AS active,"
        f" (SELECT COUNT(*) FROM student_mistakes x WHERE x.student_id=s.user_id AND x.status='mastered') AS mastered "
        f"FROM students s WHERE s.user_id IN ({members}) ORDER BY active DESC, s.last_name", (group_id,))]
    return {"top_questions": top, "students": per}


def attempt_review(conn, teacher_id: int, attempt_id: int) -> dict:
    a = conn.execute("SELECT student_id FROM test_attempts WHERE id=?", (attempt_id,)).fetchone()
    need(a, 404, "not_found", "Urinish topilmadi.")
    ensure_teacher_student(conn, teacher_id, a["student_id"])
    return exam.result_for(conn, attempt_id)


def get_attendance(conn, teacher_id: int | None, group_id: int, lesson_date: str) -> list[dict]:
    if teacher_id is not None:
        ensure_teacher_group(conn, teacher_id, group_id)
    d = check_date(lesson_date, "Dars sanasi")
    return [dict(r) for r in conn.execute(
        "SELECT s.user_id AS student_id,s.first_name,s.last_name,a.status,a.note FROM group_members m "
        "JOIN students s ON s.user_id=m.student_id LEFT JOIN attendance a ON a.student_id=s.user_id AND a.group_id=m.group_id AND a.lesson_date=? "
        "WHERE m.group_id=? AND m.left_at IS NULL ORDER BY s.last_name,s.first_name", (d, group_id))]


def mark_attendance(conn, actor_id: int, role: str, group_id: int, lesson_date: str, records: list[dict]) -> dict:
    """Ustoz: faqat o'z guruhi, kelajak sanasi yo'q, tahrir muddati sozlanadi. Boshqaruvchi: cheklovsiz. O'zgarishlar auditda."""
    d = check_date(lesson_date, "Dars sanasi")
    need(isinstance(records, list) and records, 422, "validation", "Davomat ro'yxati bo'sh.")
    need(d <= today(), 422, "validation", "Kelajak sanasiga davomat belgilab bo'lmaydi.")
    window_h = int(sysset.get(conn, "attendance_edit_hours"))
    now = utcnow()
    changed = 0
    with tx(conn):
        need(conn.execute("SELECT 1 FROM groups WHERE id=?", (group_id,)).fetchone(), 404, "not_found", "Guruh topilmadi.")
        if role == "teacher":
            ensure_teacher_group(conn, actor_id, group_id)
        members = {r[0] for r in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (group_id,))}
        for rec in records:
            sid, status = rec.get("student_id"), rec.get("status")
            need(status in STATUSES, 422, "validation", "Davomat holati noto'g'ri.")
            need(sid in members, 422, "validation", f"O'quvchi #{sid} bu guruh a'zosi emas.")
            old = conn.execute("SELECT * FROM attendance WHERE student_id=? AND group_id=? AND lesson_date=?", (sid, group_id, d)).fetchone()
            if old and role == "teacher":
                age_h = (from_iso(now) - from_iso(old["marked_at"])).total_seconds() / 3600
                need(age_h <= window_h, 403, "edit_window_closed", f"Davomatni tahrirlash muddati ({window_h} soat) tugagan.")
            note = (rec.get("note") or None)
            if old and old["status"] == status and old["note"] == note:
                continue
            conn.execute("INSERT INTO attendance(student_id,group_id,lesson_date,status,note,marked_by,marked_at,updated_at) "
                         "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(student_id,group_id,lesson_date) DO UPDATE SET "
                         "status=excluded.status, note=excluded.note, updated_at=excluded.updated_at",
                         (sid, group_id, d, status, note, actor_id, now, now))
            changed += 1
            if old:
                audit.log(conn, actor_id, "attendance.update", "attendance", f"{sid}:{group_id}:{d}",
                          before={"status": old["status"]}, after={"status": status})
        audit.log(conn, actor_id, "attendance.mark", "group", group_id, after={"date": d, "changed": changed})
    return {"changed": changed}
