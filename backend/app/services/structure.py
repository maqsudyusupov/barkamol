"""Kurs, guruh, ustoz biriktirish, o'qishga yozilish, ko'chirish (tarix saqlanadi)."""
from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit, finance
from .common import check_date, need, today


def create_course(conn, actor_id: int, name: str, category: str, duration_days: int) -> dict:
    need((name or "").strip() and (category or "").strip(), 422, "validation", "Kurs nomi va toifasi kiritilishi shart.")
    need(isinstance(duration_days, int) and duration_days > 0, 422, "validation", "Davomiylik kunlarda, 0 dan katta bo'lishi kerak.")
    now = utcnow()
    with tx(conn):
        cur = conn.execute("INSERT INTO courses(name,category,duration_days,created_at,updated_at) VALUES (?,?,?,?,?)",
                           (name.strip(), category.strip(), duration_days, now, now))
        audit.log(conn, actor_id, "course.create", "course", cur.lastrowid, after={"name": name, "category": category})
    return {"id": cur.lastrowid}


def list_courses(conn) -> list[dict]:
    out = []
    for c in conn.execute("SELECT id,name,category,duration_days,status FROM courses WHERE deleted_at IS NULL ORDER BY id"):
        d = dict(c)
        d["prices"] = [dict(p) for p in conn.execute(
            "SELECT p.id,p.branch_id,b.name AS branch_name,p.price_uzs,p.valid_from,p.valid_to FROM course_prices p "
            "LEFT JOIN branches b ON b.id=p.branch_id WHERE p.course_id=? ORDER BY p.id DESC", (c["id"],))]
        out.append(d)
    return out


def create_group(conn, actor_id: int, branch_id: int, name: str, course_id: int | None = None) -> dict:
    need((name or "").strip(), 422, "validation", "Guruh nomi kiritilmagan.")
    now = utcnow()
    with tx(conn):
        need(conn.execute("SELECT 1 FROM branches WHERE id=? AND deleted_at IS NULL", (branch_id,)).fetchone(), 404, "not_found", "Filial topilmadi.")
        if course_id is not None:
            need(conn.execute("SELECT 1 FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)).fetchone(), 404, "not_found", "Kurs topilmadi.")
        cur = conn.execute("INSERT INTO groups(branch_id,course_id,name,created_at,updated_at) VALUES (?,?,?,?,?)",
                           (branch_id, course_id, name.strip(), now, now))
        audit.log(conn, actor_id, "group.create", "group", cur.lastrowid,
                  after={"name": name, "branch_id": branch_id, "course_id": course_id})
    return {"id": cur.lastrowid}


def list_groups(conn, branch_id: int | None = None) -> list[dict]:
    sql = ("SELECT g.id,g.name,g.branch_id,b.name AS branch_name,g.course_id,c.name AS course_name,g.status,"
           " (SELECT COUNT(*) FROM group_members m WHERE m.group_id=g.id AND m.left_at IS NULL) AS members,"
           " (SELECT GROUP_CONCAT(t.first_name||' '||t.last_name, ', ') FROM teacher_groups tg "
           "  JOIN teachers t ON t.user_id=tg.teacher_id WHERE tg.group_id=g.id AND tg.ended_at IS NULL) AS teachers "
           "FROM groups g JOIN branches b ON b.id=g.branch_id LEFT JOIN courses c ON c.id=g.course_id WHERE g.deleted_at IS NULL")
    args: list = []
    if branch_id:
        sql += " AND g.branch_id=?"; args.append(branch_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY g.id", args)]


def assign_teacher(conn, actor_id: int, group_id: int, teacher_id: int) -> dict:
    with tx(conn):
        need(conn.execute("SELECT 1 FROM groups WHERE id=?", (group_id,)).fetchone(), 404, "not_found", "Guruh topilmadi.")
        need(conn.execute("SELECT 1 FROM teachers WHERE user_id=?", (teacher_id,)).fetchone(), 404, "not_found", "Ustoz topilmadi.")
        need(not conn.execute("SELECT 1 FROM teacher_groups WHERE group_id=? AND teacher_id=? AND ended_at IS NULL",
                              (group_id, teacher_id)).fetchone(), 409, "conflict", "Ustoz bu guruhga allaqachon biriktirilgan.")
        conn.execute("INSERT INTO teacher_groups(teacher_id,group_id,assigned_at) VALUES (?,?,?)", (teacher_id, group_id, utcnow()))
        audit.log(conn, actor_id, "group.assign_teacher", "group", group_id, after={"teacher_id": teacher_id})
    return {"ok": True}


def unassign_teacher(conn, actor_id: int, group_id: int, teacher_id: int) -> dict:
    with tx(conn):
        cur = conn.execute("UPDATE teacher_groups SET ended_at=? WHERE group_id=? AND teacher_id=? AND ended_at IS NULL",
                           (utcnow(), group_id, teacher_id))
        need(cur.rowcount, 404, "not_found", "Faol biriktirish topilmadi.")
        audit.log(conn, actor_id, "group.unassign_teacher", "group", group_id, after={"teacher_id": teacher_id})
    return {"ok": True}


def _join_group(conn, student_id: int, group_id: int) -> None:
    conn.execute("INSERT INTO group_members(group_id,student_id,joined_at) VALUES (?,?,?)", (group_id, student_id, utcnow()))


def enroll_student(conn, actor_id: int, student_id: int, course_id: int, branch_id: int, group_id: int | None = None,
                   start_date: str | None = None, discount_uzs: int = 0, price_uzs: int | None = None,
                   create_contract: bool = True) -> dict:
    sd = check_date(start_date or today(), "Boshlanish sanasi")
    with tx(conn):
        need(conn.execute("SELECT 1 FROM students WHERE user_id=?", (student_id,)).fetchone(), 404, "not_found", "O'quvchi topilmadi.")
        need(conn.execute("SELECT 1 FROM courses WHERE id=? AND deleted_at IS NULL", (course_id,)).fetchone(), 404, "not_found", "Kurs topilmadi.")
        need(conn.execute("SELECT 1 FROM branches WHERE id=? AND deleted_at IS NULL", (branch_id,)).fetchone(), 404, "not_found", "Filial topilmadi.")
        if group_id is not None:
            g = conn.execute("SELECT branch_id FROM groups WHERE id=?", (group_id,)).fetchone()
            need(g, 404, "not_found", "Guruh topilmadi.")
            need(g["branch_id"] == branch_id, 422, "validation", "Guruh tanlangan filialga tegishli emas.")
        need(not conn.execute("SELECT 1 FROM enrollments WHERE student_id=? AND course_id=? AND status='active'",
                              (student_id, course_id)).fetchone(), 409, "conflict", "O'quvchi bu kursga allaqachon yozilgan.")
        now = utcnow()
        cur = conn.execute("INSERT INTO enrollments(student_id,course_id,branch_id,group_id,start_date,created_at,updated_at)"
                           " VALUES (?,?,?,?,?,?,?)", (student_id, course_id, branch_id, group_id, sd, now, now))
        eid = cur.lastrowid
        if group_id is not None:
            _join_group(conn, student_id, group_id)
        conn.execute("INSERT INTO student_branch_history(student_id,old_branch_id,new_branch_id,changed_by,changed_at)"
                     " VALUES (?,?,?,?,?)", (student_id, None, branch_id, actor_id, now))
        conn.execute("UPDATE students SET course_start_date=?, updated_at=? WHERE user_id=?", (sd, now, student_id))
        audit.log(conn, actor_id, "enrollment.create", "enrollment", eid,
                  after={"student_id": student_id, "course_id": course_id, "branch_id": branch_id, "group_id": group_id})
        contract = finance.create_contract_in_tx(conn, actor_id, eid, discount_uzs, price_uzs) if create_contract else None
    return {"id": eid, "contract": contract}


def move_student(conn, actor_id: int, student_id: int, group_id: int | None = None, branch_id: int | None = None) -> dict:
    """Guruh/filial almashtirilganda tarixiy a'zolik, natijalar va to'lovlar saqlanadi."""
    need(group_id is not None or branch_id is not None, 422, "validation", "Guruh yoki filial ko'rsatilishi kerak.")
    with tx(conn):
        e = conn.execute("SELECT * FROM enrollments WHERE student_id=? AND status='active' ORDER BY id DESC LIMIT 1",
                         (student_id,)).fetchone()
        need(e, 404, "not_found", "O'quvchining faol yozilishi topilmadi.")
        new_branch = branch_id if branch_id is not None else e["branch_id"]
        new_group = e["group_id"] if group_id is None else group_id
        if group_id is not None:
            g = conn.execute("SELECT branch_id FROM groups WHERE id=?", (group_id,)).fetchone()
            need(g, 404, "not_found", "Guruh topilmadi.")
            if branch_id is None:
                new_branch = g["branch_id"]
            need(g["branch_id"] == new_branch, 422, "validation", "Guruh tanlangan filialga tegishli emas.")
        elif branch_id is not None and e["group_id"] is not None:
            old_g = conn.execute("SELECT branch_id FROM groups WHERE id=?", (e["group_id"],)).fetchone()
            if old_g["branch_id"] != branch_id:
                new_group = None   # eski guruh boshqa filialda qoladi
        now = utcnow()
        if new_group != e["group_id"]:
            conn.execute("UPDATE group_members SET left_at=? WHERE student_id=? AND group_id=? AND left_at IS NULL",
                         (now, student_id, e["group_id"]))
            if new_group is not None:
                _join_group(conn, student_id, new_group)
        if new_branch != e["branch_id"]:
            conn.execute("INSERT INTO student_branch_history(student_id,old_branch_id,new_branch_id,changed_by,changed_at)"
                         " VALUES (?,?,?,?,?)", (student_id, e["branch_id"], new_branch, actor_id, now))
        conn.execute("UPDATE enrollments SET group_id=?, branch_id=?, updated_at=? WHERE id=?",
                     (new_group, new_branch, now, e["id"]))
        audit.log(conn, actor_id, "student.move", "student", student_id,
                  before={"group_id": e["group_id"], "branch_id": e["branch_id"]},
                  after={"group_id": new_group, "branch_id": new_branch})
    return {"group_id": new_group, "branch_id": new_branch}


def list_enrollments(conn, student_id: int | None = None, group_id: int | None = None) -> list[dict]:
    sql = ("SELECT e.id,e.student_id,s.first_name,s.last_name,e.course_id,c.name AS course_name,e.branch_id,"
           " b.name AS branch_name,e.group_id,g.name AS group_name,e.start_date,e.status "
           "FROM enrollments e JOIN students s ON s.user_id=e.student_id JOIN courses c ON c.id=e.course_id "
           "JOIN branches b ON b.id=e.branch_id LEFT JOIN groups g ON g.id=e.group_id WHERE 1=1")
    args: list = []
    if student_id:
        sql += " AND e.student_id=?"; args.append(student_id)
    if group_id:
        sql += " AND e.group_id=?"; args.append(group_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY e.id DESC LIMIT 200", args)]
