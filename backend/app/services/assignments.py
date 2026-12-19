"""Biriktirish markazi: dars, material va testlarni guruhlarga biriktirish — ko'rish, ko'plab belgilab birdan biriktirish, olib tashlash.
Ustoz faqat o'z guruhlari bilan ishlaydi; Boshqaruvchi/Dasturchi barcha guruhlar bilan."""
from ..db import tx, utcnow
from ..errors import ServiceError
from . import audit, notify
from .common import need, parse_dt
from .teacher_scope import teacher_group_ids

MAX_ITEMS = 100
MAX_GROUPS = 100
_KIND = {"lesson": ("lessons", "lesson_assignments", "lesson_id", "dars", "darslar"),
         "material": ("materials", "material_assignments", "material_id", "material", "materiallar")}


def _allowed_ids(conn, actor_id: int, role: str) -> set[int]:
    if role == "teacher":
        return set(teacher_group_ids(conn, actor_id))
    return {r[0] for r in conn.execute("SELECT id FROM groups WHERE deleted_at IS NULL")}


def targets(conn, actor_id: int, role: str) -> list[dict]:
    """Biriktirish mumkin bo'lgan guruhlar (faol, o'chirilmagan)."""
    ids = sorted(_allowed_ids(conn, actor_id, role))
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    return [dict(r) for r in conn.execute(
        f"SELECT g.id,g.name,b.name AS branch_name,c.name AS course_name,"
        f"(SELECT COUNT(*) FROM group_members m WHERE m.group_id=g.id AND m.left_at IS NULL) AS members "
        f"FROM groups g JOIN branches b ON b.id=g.branch_id LEFT JOIN courses c ON c.id=g.course_id "
        f"WHERE g.deleted_at IS NULL AND g.id IN ({marks}) ORDER BY b.name,g.name", ids)]


def _ids(values, label: str, limit: int) -> list[int]:
    need(isinstance(values, list) and values, 422, "validation", f"Kamida bitta {label} tanlang.")
    need(len(values) <= limit, 422, "validation", f"Bir vaqtda ko'pi bilan {limit} ta {label} tanlash mumkin.")
    out = []
    for v in values:
        need(isinstance(v, int) and not isinstance(v, bool), 422, "validation", f"{label.capitalize()} identifikatori noto'g'ri.")
        if v not in out:
            out.append(v)
    return out


def _check_groups(conn, actor_id, role, gids, allow_empty=False):
    allowed = _allowed_ids(conn, actor_id, role)
    for g in gids:
        if g not in allowed:
            if role == "teacher" and conn.execute("SELECT 1 FROM groups WHERE id=? AND deleted_at IS NULL", (g,)).fetchone():
                raise ServiceError(403, "forbidden", "Bu guruh sizga biriktirilmagan.")
            raise ServiceError(404, "not_found", f"Guruh #{g} topilmadi.")
    return allowed


def _state(a_start: str, a_end: str, now: str) -> str:
    return "upcoming" if now < a_start else "open" if now <= a_end else "closed"


def overview(conn, actor_id: int, role: str, kind: str, ids: list[int]) -> dict:
    """{item_id: {"groups":[...], ...}} — har element qaysi guruhlarga biriktirilgani."""
    need(kind in ("lesson", "material", "test"), 422, "validation", "Tur noto'g'ri.")
    ids = _ids(ids, "element", MAX_ITEMS)
    allowed = _allowed_ids(conn, actor_id, role)
    marks = ",".join("?" * len(ids))
    out: dict = {i: {"groups": []} for i in ids}
    if kind in _KIND:
        _, table, col, _, _ = _KIND[kind]
        for r in conn.execute(f"SELECT a.{col} AS item,g.id AS gid,g.name FROM {table} a JOIN groups g ON g.id=a.group_id "
                              f"WHERE a.{col} IN ({marks}) AND g.deleted_at IS NULL ORDER BY g.name", ids):
            if r["gid"] in allowed:
                out[r["item"]]["groups"].append({"group_id": r["gid"], "name": r["name"]})
        return out
    now = utcnow()
    student_scope = None
    if role == "teacher":
        student_scope = {r[0] for r in conn.execute(
            "SELECT m.student_id FROM group_members m WHERE m.left_at IS NULL AND m.group_id IN (SELECT group_id FROM teacher_groups WHERE teacher_id=? AND ended_at IS NULL)", (actor_id,))}
    for o in out.values():
        o["students"] = 0
    for r in conn.execute(f"SELECT a.id,a.test_id,a.target_type,a.target_id,a.start_at,a.deadline_at,a.attempts_limit,a.pass_percent,g.name,"
                          f"(SELECT COUNT(*) FROM test_attempts t WHERE t.assignment_id=a.id) AS attempts "
                          f"FROM test_assignments a LEFT JOIN groups g ON a.target_type='group' AND g.id=a.target_id "
                          f"WHERE a.test_id IN ({marks}) ORDER BY a.deadline_at DESC", ids):
        if r["target_type"] == "group":
            if r["target_id"] in allowed and r["name"] is not None:
                out[r["test_id"]]["groups"].append({
                    "assignment_id": r["id"], "group_id": r["target_id"], "name": r["name"], "state": _state(r["start_at"], r["deadline_at"], now),
                    "start_at": r["start_at"], "deadline_at": r["deadline_at"], "attempts_limit": r["attempts_limit"],
                    "pass_percent": r["pass_percent"], "attempts": r["attempts"]})
        elif student_scope is None or r["target_id"] in student_scope:
            out[r["test_id"]]["students"] += 1
    return out


def bulk_content(conn, actor_id: int, role: str, kind: str, item_ids: list[int], group_ids: list[int], mode: str) -> dict:
    """Dars/materiallarni guruhlarga qo'shish (add), olib tashlash (remove) yoki bitta element uchun to'liq almashtirish (set)."""
    need(kind in _KIND, 422, "validation", "Tur noto'g'ri.")
    need(mode in ("add", "remove", "set"), 422, "validation", "Rejim noto'g'ri.")
    items = _ids(item_ids, "element", MAX_ITEMS)
    gids = _ids(group_ids, "guruh", MAX_GROUPS) if (mode != "set" or group_ids) else []
    need(mode != "set" or len(items) == 1, 422, "validation", "«Almashtirish» rejimi faqat bitta element uchun.")
    table_items, table, col, one, many = _KIND[kind]
    added = removed = 0
    skipped: list[dict] = []
    with tx(conn):
        allowed = _check_groups(conn, actor_id, role, gids)
        rows = {r["id"]: r for r in conn.execute(
            f"SELECT id,title,status,deleted_at FROM {table_items} WHERE id IN ({','.join('?' * len(items))})", items)}
        new_by_group: dict[int, list[str]] = {}
        for it in items:
            r = rows.get(it)
            if not r or r["deleted_at"] is not None:
                skipped.append({"id": it, "reason": "not_found"}); continue
            to_add = gids if mode in ("add", "set") else []
            to_remove = gids if mode == "remove" else []
            if mode == "set":
                have = {x[0] for x in conn.execute(f"SELECT group_id FROM {table} WHERE {col}=?", (it,))}
                to_remove = sorted((have & allowed) - set(gids))      # ustoz boshqa guruhlardagi biriktirishlarga tegmaydi
            if to_add and r["status"] != "published":
                skipped.append({"id": it, "reason": "not_published"}); to_add = []
            for g in to_add:
                if conn.execute(f"INSERT OR IGNORE INTO {table}({col},group_id) VALUES (?,?)", (it, g)).rowcount:
                    added += 1; new_by_group.setdefault(g, []).append(r["title"])
            for g in to_remove:
                removed += conn.execute(f"DELETE FROM {table} WHERE {col}=? AND group_id=?", (it, g)).rowcount
        for g, titles in new_by_group.items():            # faqat YANGI biriktirilganlar haqida, guruhga bitta xabar
            students = [x[0] for x in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (g,))]
            if len(titles) == 1:
                notify.push(conn, students, f"Yangi {one}", f"«{titles[0]}» {one}i ochildi.")
            else:
                notify.push(conn, students, f"Yangi {many}", f"{len(titles)} ta yangi {one} ochildi.")
        if added or removed:
            audit.log(conn, actor_id, f"{kind}.assign_bulk", kind, items[0] if len(items) == 1 else None,
                      after={"items": items, "groups": gids, "mode": mode, "added": added, "removed": removed})
    return {"added": added, "removed": removed, "skipped": skipped}


def bulk_tests(conn, actor_id: int, role: str, test_ids: list[int], group_ids: list[int], start_at: str, deadline_at: str,
               attempts_limit: int = 1, pass_percent: int = 60) -> dict:
    """Bir nechta testni bir nechta guruhga bir xil shartlar bilan topshiriq qilib berish."""
    items, gids = _ids(test_ids, "test", MAX_ITEMS), _ids(group_ids, "guruh", MAX_GROUPS)
    sa, da = parse_dt(start_at, "Boshlanish vaqti"), parse_dt(deadline_at, "Tugash vaqti")
    need(da > sa, 422, "validation", "Tugash vaqti boshlanishdan keyin bo'lishi kerak.")
    need(isinstance(attempts_limit, int) and attempts_limit >= 1, 422, "validation", "Urinishlar soni kamida 1.")
    need(isinstance(pass_percent, int) and 1 <= pass_percent <= 100, 422, "validation", "O'tish foizi 1 dan 100 gacha.")
    created = 0
    skipped: list[dict] = []
    now = utcnow()
    with tx(conn):
        _check_groups(conn, actor_id, role, gids)
        tests = {r["id"]: r for r in conn.execute(
            f"SELECT id,title,status,deleted_at FROM test_collections WHERE id IN ({','.join('?' * len(items))})", items)}
        titles_by_group: dict[int, list[str]] = {}
        for tid in items:
            t = tests.get(tid)
            if not t or t["deleted_at"] is not None:
                skipped.append({"id": tid, "reason": "not_found"}); continue
            if t["status"] != "published":
                skipped.append({"id": tid, "reason": "not_published"}); continue
            for g in gids:
                if conn.execute("SELECT 1 FROM test_assignments WHERE test_id=? AND target_type='group' AND target_id=? AND deadline_at>=?",
                                (tid, g, now)).fetchone():
                    skipped.append({"id": tid, "group_id": g, "reason": "already_active"}); continue
                cur = conn.execute("INSERT INTO test_assignments(test_id,target_type,target_id,start_at,deadline_at,attempts_limit,pass_percent,created_by,created_at) "
                                   "VALUES (?,?,?,?,?,?,?,?,?)", (tid, "group", g, sa, da, attempts_limit, pass_percent, actor_id, now))
                created += 1; titles_by_group.setdefault(g, []).append(t["title"])
                audit.log(conn, actor_id, "test.assign", "assignment", cur.lastrowid, after={"test_id": tid, "target": f"group:{g}"})
        notified = 0
        for g, titles in titles_by_group.items():
            students = [x[0] for x in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (g,))]
            notify.push(conn, students, "Yangi test topshirig'i" if len(titles) == 1 else "Yangi test topshiriqlari",
                        f"«{titles[0]}» testini muddatgacha topshiring." if len(titles) == 1 else f"{len(titles)} ta yangi test topshirig'i berildi. Muddatgacha topshiring.")
            notified += len(students)
    return {"created": created, "skipped": skipped, "students_notified": notified}


def revoke_test(conn, actor_id: int, role: str, aid: int) -> dict:
    """Topshiriqni bekor qilish: hech kim boshlamagan bo'lsa o'chiriladi, boshlangan bo'lsa muddati hozirga tugatiladi (natijalar saqlanadi)."""
    with tx(conn):
        a = conn.execute("SELECT * FROM test_assignments WHERE id=?", (aid,)).fetchone()
        need(a, 404, "not_found", "Topshiriq topilmadi.")
        if role == "teacher":
            if a["target_type"] == "group":
                need(a["target_id"] in set(teacher_group_ids(conn, actor_id)), 403, "forbidden", "Bu guruh sizga biriktirilmagan.")
            else:
                need(conn.execute("SELECT 1 FROM group_members m JOIN teacher_groups tg ON tg.group_id=m.group_id WHERE m.student_id=? AND m.left_at IS NULL "
                                  "AND tg.teacher_id=? AND tg.ended_at IS NULL", (a["target_id"], actor_id)).fetchone(), 403, "forbidden", "Bu o'quvchi sizning guruhingizda emas.")
        now = utcnow()
        used = conn.execute("SELECT COUNT(*) FROM test_attempts WHERE assignment_id=?", (aid,)).fetchone()[0]
        if not used:
            conn.execute("DELETE FROM test_assignments WHERE id=?", (aid,)); action = "deleted"
        else:
            need(a["deadline_at"] > now, 409, "conflict", "Topshiriq muddati allaqachon tugagan.")
            conn.execute("UPDATE test_assignments SET deadline_at=?, start_at=MIN(start_at,?) WHERE id=?", (now, now, aid)); action = "closed"
        audit.log(conn, actor_id, "test.revoke", "assignment", aid, after={"action": action})
    return {"action": action}
