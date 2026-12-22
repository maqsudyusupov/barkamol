"""Boshqaruvchi boshqaruv amallari: filial, foydalanuvchi, imtihon profili. Hammasi auditga yoziladi."""
import json
import sqlite3

from ..config import Settings
from ..db import tx, utcnow
from ..errors import ServiceError
from ..security import hash_password
from . import audit, usage
from .auth import _check_password_policy, revoke_user_sessions
from .common import check_date, like_escape, normalize_uz

ROLES = ("student", "teacher", "founder", "developer")
FOUNDER_MANAGES = ("student", "teacher")   # Boshqaruvchi faqat ustoz va o'quvchilarni boshqaradi; Boshqaruvchi/Dasturchi akkauntlari — faqat Dasturchi


def _check_manage(actor_role: str, target_role: str) -> None:
    if actor_role != "developer" and target_role not in FOUNDER_MANAGES:
        raise ServiceError(403, "forbidden", "Bu turdagi akkauntni faqat Dasturchi boshqara oladi.")


_check_date = check_date


def create_branch(conn: sqlite3.Connection, actor_id: int, name: str, address=None, phone=None) -> dict:
    name = (name or "").strip()
    if not name:
        raise ServiceError(422, "validation", "Filial nomi kiritilmagan.")
    now = utcnow()
    with tx(conn):
        try:
            cur = conn.execute("INSERT INTO branches(name,address,phone,created_at,updated_at) VALUES (?,?,?,?,?)",
                               (name, address, phone, now, now))
        except sqlite3.IntegrityError:
            raise ServiceError(409, "conflict", "Bunday nomli filial mavjud.")
        audit.log(conn, actor_id, "branch.create", "branch", cur.lastrowid, after={"name": name})
    return {"id": cur.lastrowid, "name": name, "address": address, "phone": phone, "status": "active"}


def list_branches(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id,name,address,phone,status FROM branches WHERE deleted_at IS NULL ORDER BY id")]


def create_user(conn: sqlite3.Connection, cfg: Settings, actor_id: int, *, username: str, password: str,
                role: str, first_name: str = "", last_name: str = "", phone: str | None = None,
                birth_date: str | None = None, course_start_date: str | None = None,
                actor_role: str = "developer") -> dict:
    """Ochiq self-registration yo'q. Ustoz/o'quvchini Boshqaruvchi yoki Dasturchi, Boshqaruvchi/Dasturchi'ni faqat Dasturchi yaratadi.
    Parolni yaratuvchi tayinlaydi, foydalanuvchi uni almashtirishga majburlanmaydi (2.3-band).
    Login = username, parol = password. O'quvchi/ustoz: ism, familiya, tug'ilgan sana;
    o'quvchi uchun qo'shimcha: kursni boshlagan sana."""
    username = (username or "").strip()
    if role in ("student", "teacher"):
        birth_date = _check_date(birth_date, "Tug'ilgan sana")
    if role == "student":
        course_start_date = _check_date(course_start_date, "Kurs boshlangan sana")
    if role not in ROLES:
        raise ServiceError(422, "validation", "Noto'g'ri rol.")
    _check_manage(actor_role, role)
    if len(username) < 3:
        raise ServiceError(422, "validation", "Login kamida 3 belgidan iborat bo'lishi kerak.")
    _check_password_policy(password, cfg, role)
    if role in ("student", "teacher") and not (first_name.strip() and last_name.strip()):
        raise ServiceError(422, "validation", "Ism va familiya kiritilishi shart.")
    now = utcnow()
    with tx(conn):
        try:
            cur = conn.execute(
                "INSERT INTO users(username,password_hash,role,must_change_password,created_at,updated_at,first_name,last_name,phone)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (username, hash_password(password), role, 0, now, now,
                 first_name.strip() or None if role in ("founder", "developer") else None,
                 last_name.strip() or None if role in ("founder", "developer") else None,
                 phone if role in ("founder", "developer") else None))
        except sqlite3.IntegrityError:
            raise ServiceError(409, "conflict", "Bunday login band.")
        uid = cur.lastrowid
        if role == "student":
            conn.execute("INSERT INTO students(user_id,first_name,last_name,phone,birth_date,course_start_date,"
                         "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                         (uid, first_name.strip(), last_name.strip(), phone, birth_date, course_start_date, now, now))
        elif role == "teacher":
            conn.execute("INSERT INTO teachers(user_id,first_name,last_name,phone,birth_date,created_at,updated_at)"
                         " VALUES (?,?,?,?,?,?,?)",
                         (uid, first_name.strip(), last_name.strip(), phone, birth_date, now, now))
        audit.log(conn, actor_id, "user.create", "user", uid, after={"username": username, "role": role})
    return {"id": uid, "username": username, "role": role, "status": "active"}


def list_users(conn: sqlite3.Connection, role: str | None = None, limit: int = 20, offset: int = 0,
               q: str | None = None, actor_role: str = "developer", status: str | None = None) -> list[dict]:
    limit = max(1, min(limit, 50))
    sql = ("SELECT u.id,u.username,u.role,u.status,u.created_at,"
           " COALESCE(s.first_name,t.first_name) AS first_name, COALESCE(s.last_name,t.last_name) AS last_name,"
           " COALESCE(s.birth_date,t.birth_date) AS birth_date, s.course_start_date, u.last_seen_at,"
           " EXISTS(SELECT 1 FROM user_sessions x WHERE x.user_id=u.id AND x.revoked_at IS NULL AND x.last_seen_at>?) AS online"
           " FROM users u LEFT JOIN students s ON s.user_id=u.id LEFT JOIN teachers t ON t.user_id=u.id")
    args: list = [usage.online_cutoff()]
    where = []
    if actor_role != "developer":
        where.append("u.role IN ('student','teacher')")
    if status:
        where.append("u.status=?"); args.append(status)
    else:
        where.append("u.status!='archived'")   # o'chirilgan akkauntlar alohida ko'rinadi (status=archived)
    if role:
        where.append("u.role=?"); args.append(role)
    if q and q.strip():
        like = f"%{like_escape(normalize_uz(q))}%"
        where.append("(lower(u.username) LIKE ? ESCAPE '\\' OR lower(COALESCE(s.first_name,t.first_name,'')||' '||"
                     "COALESCE(s.last_name,t.last_name,'')) LIKE ? ESCAPE '\\')")
        args += [like, like]
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY u.id LIMIT ? OFFSET ?"
    return [{**dict(r), "online": bool(r["online"])} for r in conn.execute(sql, (*args, limit, max(0, offset)))]


def update_profile(conn: sqlite3.Connection, actor_id: int, user_id: int, first_name=None, last_name=None, phone=None,
                   birth_date=None, course_start_date=None) -> dict:
    """O'quvchi/ustoz shaxsiy ma'lumotlarini tahrirlash (audit bilan)."""
    with tx(conn):
        u = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if not u or u["role"] not in ("student", "teacher"):
            raise ServiceError(404, "not_found", "O'quvchi yoki ustoz topilmadi.")
        table = "students" if u["role"] == "student" else "teachers"
        old = dict(conn.execute(f"SELECT * FROM {table} WHERE user_id=?", (user_id,)).fetchone())
        new = {"first_name": (first_name or old["first_name"]).strip(), "last_name": (last_name or old["last_name"]).strip(),
               "phone": old["phone"] if phone is None else (phone.strip() or None),
               "birth_date": check_date(birth_date, "Tug'ilgan sana") if birth_date else old["birth_date"]}
        if not new["first_name"] or not new["last_name"]:
            raise ServiceError(422, "validation", "Ism va familiya bo'sh bo'lmasligi kerak.")
        sets = "first_name=?,last_name=?,phone=?,birth_date=?"
        args = [new["first_name"], new["last_name"], new["phone"], new["birth_date"]]
        if u["role"] == "student" and course_start_date:
            new["course_start_date"] = check_date(course_start_date, "Kurs boshlangan sana")
            sets += ",course_start_date=?"; args.append(new["course_start_date"])
        conn.execute(f"UPDATE {table} SET {sets},updated_at=? WHERE user_id=?", (*args, utcnow(), user_id))
        audit.log(conn, actor_id, "user.update_profile", "user", user_id,
                  before={k: old.get(k) for k in new}, after=new)
    return {"id": user_id}


def set_user_status(conn: sqlite3.Connection, actor_id: int, user_id: int, status: str, actor_role: str = "developer") -> dict:
    """active — faollashtirish/tiklash, blocked — bloklash, archived — o'chirish (ma'lumotlar tarixi saqlanadi, kirish yopiladi)."""
    if status not in ("active", "blocked", "archived"):
        raise ServiceError(422, "validation", "Holat 'active', 'blocked' yoki 'archived' bo'lishi kerak.")
    with tx(conn):
        u = conn.execute("SELECT id,status,role FROM users WHERE id=?", (user_id,)).fetchone()
        if not u:
            raise ServiceError(404, "not_found", "Foydalanuvchi topilmadi.")
        _check_manage(actor_role, u["role"])
        if u["id"] == actor_id and status != "active":
            raise ServiceError(409, "conflict", "O'z akkauntingizni bloklab yoki o'chirib bo'lmaydi.")
        if status != "active" and u["role"] in ("founder", "developer") and u["status"] == "active":
            left = conn.execute("SELECT COUNT(*) FROM users WHERE role=? AND status='active' AND id!=?", (u["role"], user_id)).fetchone()[0]
            if u["role"] == "developer" and left == 0:
                raise ServiceError(409, "conflict", "Oxirgi faol Dasturchi akkauntini bloklab yoki o'chirib bo'lmaydi.")
        conn.execute("UPDATE users SET status=?, updated_at=? WHERE id=?", (status, utcnow(), user_id))
        revoked = revoke_user_sessions(conn, user_id, "blocked" if status == "blocked" else "deleted") if status != "active" else 0
        action = {"blocked": "user.block", "archived": "user.delete", "active": "user.unblock" if u["status"] == "blocked" else "user.restore"}[status]
        audit.log(conn, actor_id, action, "user", user_id,
                  before={"status": u["status"]}, after={"status": status, "sessions_revoked": revoked})
    return {"id": user_id, "status": status}


# ---- Imtihon profillari (v2.1, 1.3-band) -------------------------------------------------

def list_exam_profiles(conn: sqlite3.Connection, include_archived: bool = True) -> list[dict]:
    """Profillar + foydalanish statistikasi (urinishlar, o'tganlar, o'rtacha natija)."""
    rows = conn.execute(
        "SELECT p.*, COALESCE(a.n,0) AS attempts, COALESCE(a.passed,0) AS passed_count, a.avg_pct "
        "FROM exam_profiles p LEFT JOIN (SELECT exam_profile_id, COUNT(*) n, SUM(passed) passed, "
        "ROUND(AVG(score*100.0/NULLIF(total,0)),0) avg_pct FROM test_attempts WHERE status='scored' AND exam_profile_id IS NOT NULL "
        "GROUP BY exam_profile_id) a ON a.exam_profile_id=p.id ORDER BY p.id")
    out = []
    for r in rows:
        d = dict(r)
        d["selection_rules"] = json.loads(d["selection_rules"] or "{}")
        if include_archived or d["status"] != "archived":
            out.append(d)
    return out


def _check_rules(conn, question_count: int, pass_threshold: int, duration_seconds: int, rules) -> dict:
    need_(isinstance(question_count, int) and 1 <= question_count <= 200, "Savollar soni 1 dan 200 gacha bo'lishi kerak.")
    need_(isinstance(duration_seconds, int) and 60 <= duration_seconds <= 6 * 3600, "Vaqt 1 daqiqadan 6 soatgacha bo'lishi kerak.")
    need_(isinstance(pass_threshold, int) and 0 <= pass_threshold <= question_count, "O'tish bali savollar sonidan oshmasligi kerak.")
    rules = rules if isinstance(rules, dict) else {}
    out: dict = {}
    per = rules.get("per_category")
    if per:
        need_(isinstance(per, dict), "Toifa kvotalari noto'g'ri.")
        clean = {}
        for k, v in per.items():
            need_(str(k).isdigit() and isinstance(v, int) and v > 0, "Toifa kvotalari noto'g'ri.")
            need_(conn.execute("SELECT 1 FROM question_categories WHERE id=?", (int(k),)).fetchone(), f"Toifa #{k} topilmadi.")
            clean[str(int(k))] = v
        need_(sum(clean.values()) == question_count, f"Toifalar bo'yicha savollar yig'indisi ({sum(clean.values())}) umumiy songa ({question_count}) teng bo'lishi kerak.")
        out["per_category"] = clean
    return out


def need_(cond, msg):
    if not cond:
        raise ServiceError(422, "validation", msg)


def create_exam_profile(conn: sqlite3.Connection, actor_id: int, *, name: str, category: str,
                        question_count: int, duration_seconds: int, pass_threshold: int,
                        allowed_errors: int | None = None, mode: str = "exam",
                        feedback_policy: str = "after_submit", selection_rules: dict | None = None,
                        description: str = "") -> dict:
    name = (name or "").strip()
    need_(1 <= len(name) <= 100, "Nomi 1–100 belgi bo'lishi kerak.")
    need_(mode in ("exam", "practice"), "Rejim noto'g'ri.")
    rules = _check_rules(conn, question_count, pass_threshold, duration_seconds, selection_rules)
    now = utcnow()
    with tx(conn):
        cur = conn.execute(
            "INSERT INTO exam_profiles(name,category,mode,question_count,duration_seconds,pass_threshold,"
            "allowed_errors,selection_rules,feedback_policy,source_note,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, (category or "B").strip()[:20], mode, question_count, duration_seconds, pass_threshold,
             question_count - pass_threshold, json.dumps(rules, ensure_ascii=False), "after_submit", (description or "").strip()[:300], now, now))
        audit.log(conn, actor_id, "exam_profile.create", "exam_profile", cur.lastrowid, after={"name": name, "category": category})
    return {"id": cur.lastrowid, "status": "draft"}


def update_exam_profile(conn: sqlite3.Connection, actor_id: int, profile_id: int, *, name: str, category: str,
                        question_count: int, duration_seconds: int, pass_threshold: int, mode: str = "exam",
                        selection_rules: dict | None = None, description: str = "", **_ignored) -> dict:
    name = (name or "").strip()
    need_(1 <= len(name) <= 100, "Nomi 1–100 belgi bo'lishi kerak.")
    need_(mode in ("exam", "practice"), "Rejim noto'g'ri.")
    rules = _check_rules(conn, question_count, pass_threshold, duration_seconds, selection_rules)
    with tx(conn):
        p = conn.execute("SELECT * FROM exam_profiles WHERE id=?", (profile_id,)).fetchone()
        if not p:
            raise ServiceError(404, "not_found", "Profil topilmadi.")
        core = (p["question_count"], p["duration_seconds"], p["pass_threshold"], p["selection_rules"] or "{}")
        new_rules = json.dumps(rules, ensure_ascii=False)
        bump = 1 if core != (question_count, duration_seconds, pass_threshold, new_rules) else 0   # natijalar o'z versiyasi bilan qoladi
        conn.execute("UPDATE exam_profiles SET name=?,category=?,mode=?,question_count=?,duration_seconds=?,pass_threshold=?,allowed_errors=?,"
                     "selection_rules=?,source_note=?,version=version+?,updated_at=? WHERE id=?",
                     (name, (category or "B").strip()[:20], mode, question_count, duration_seconds, pass_threshold, question_count - pass_threshold,
                      new_rules, (description or "").strip()[:300], bump, utcnow(), profile_id))
        audit.log(conn, actor_id, "exam_profile.update", "exam_profile", profile_id,
                  before={"question_count": p["question_count"], "duration_seconds": p["duration_seconds"], "pass_threshold": p["pass_threshold"]},
                  after={"question_count": question_count, "duration_seconds": duration_seconds, "pass_threshold": pass_threshold})
    return {"id": profile_id}


_STATUS_FLOW = {"publish": ("published", ("draft", "archived", "published")), "unpublish": ("draft", ("published",)),
                "archive": ("archived", ("draft", "published")), "restore": ("draft", ("archived",))}


def set_exam_profile_status(conn: sqlite3.Connection, actor_id: int, profile_id: int, action: str) -> dict:
    """Bir bosishda: nashr qilish / qoralamaga qaytarish / arxivlash / arxivdan chiqarish."""
    need_(action in _STATUS_FLOW, "Noma'lum amal.")
    status, allowed = _STATUS_FLOW[action]
    with tx(conn):
        p = conn.execute("SELECT * FROM exam_profiles WHERE id=?", (profile_id,)).fetchone()
        if not p:
            raise ServiceError(404, "not_found", "Profil topilmadi.")
        if p["status"] not in allowed:
            raise ServiceError(409, "bad_state", "Bu amal profilning hozirgi holatiga mos emas.")
        conn.execute("UPDATE exam_profiles SET status=?, source_verified=CASE WHEN ?='published' THEN 1 ELSE source_verified END, updated_at=? WHERE id=?",
                     (status, status, utcnow(), profile_id))
        audit.log(conn, actor_id, f"exam_profile.{action}", "exam_profile", profile_id, before={"status": p["status"]}, after={"status": status})
    return {"id": profile_id, "status": status}


def publish_exam_profile(conn: sqlite3.Connection, actor_id: int, profile_id: int, source_note: str = "") -> dict:
    """Bir bosishda nashr (rasmiy manba yozish talab qilinmaydi). Izoh ixtiyoriy."""
    r = set_exam_profile_status(conn, actor_id, profile_id, "publish")
    if (source_note or "").strip():
        with tx(conn):
            conn.execute("UPDATE exam_profiles SET source_note=? WHERE id=?", (source_note.strip()[:300], profile_id))
    return r


def delete_exam_profile(conn: sqlite3.Connection, actor_id: int, profile_id: int) -> dict:
    """Hech ishlatilmagan profilni butunlay o'chiradi; natijalari bor bo'lsa arxivlash kerak."""
    with tx(conn):
        p = conn.execute("SELECT * FROM exam_profiles WHERE id=?", (profile_id,)).fetchone()
        if not p:
            raise ServiceError(404, "not_found", "Profil topilmadi.")
        if conn.execute("SELECT 1 FROM test_attempts WHERE exam_profile_id=?", (profile_id,)).fetchone():
            raise ServiceError(409, "in_use", "Bu profil bilan imtihon topshirilgan — natijalar saqlanishi uchun uni o'chirib bo'lmaydi. Arxivlang.")
        conn.execute("DELETE FROM exam_profiles WHERE id=?", (profile_id,))
        audit.log(conn, actor_id, "exam_profile.delete", "exam_profile", profile_id, before={"name": p["name"]})
    return {"ok": True}


def duplicate_exam_profile(conn: sqlite3.Connection, actor_id: int, profile_id: int) -> dict:
    p = conn.execute("SELECT * FROM exam_profiles WHERE id=?", (profile_id,)).fetchone()
    if not p:
        raise ServiceError(404, "not_found", "Profil topilmadi.")
    return create_exam_profile(conn, actor_id, name=f"{p['name']} (nusxa)"[:100], category=p["category"], question_count=p["question_count"],
                               duration_seconds=p["duration_seconds"], pass_threshold=p["pass_threshold"], mode=p["mode"],
                               selection_rules=json.loads(p["selection_rules"] or "{}"), description=p["source_note"] or "")


def check_exam_profile(conn: sqlite3.Connection, profile_id: int) -> dict:
    """Bazada shu profil uchun yetarli (imtihonga yaroqli) savol bormi? Tasodifiy sinov tanlovi, hech narsa yozilmaydi."""
    from . import exam
    p = conn.execute("SELECT * FROM exam_profiles WHERE id=?", (profile_id,)).fetchone()
    if not p:
        raise ServiceError(404, "not_found", "Profil topilmadi.")
    available = len(exam._pick(conn, 10_000, exam_safe=True))
    try:
        exam._select_for_profile(conn, p)
        return {"ok": True, "available": available, "message": f"Tayyor: bazada {available} ta yaroqli savol bor."}
    except ServiceError as e:
        return {"ok": False, "available": available, "message": e.message}


def _audit_where(actor_id=None, action=None, entity_type=None, date_from=None, date_to=None, q=None, p=""):
    where, args = [], []
    if actor_id:
        where.append(p + "actor_id=?"); args.append(actor_id)
    if action:
        where.append(p + "action LIKE ? ESCAPE '\\'"); args.append(action.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    if entity_type:
        where.append(p + "entity_type=?"); args.append(entity_type)
    if date_from:
        where.append(p + "created_at>=?"); args.append(date_from)
    if date_to:
        where.append(p + "created_at<?"); args.append(date_to + "~")
    if q:
        where.append(f"({p}entity_id=? OR {p}after_data LIKE ? ESCAPE '\\' OR {p}before_data LIKE ? ESCAPE '\\')")
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        args += [q, like, like]
    return (" WHERE " + " AND ".join(where)) if where else "", args


def list_audit(conn: sqlite3.Connection, limit: int = 20, offset: int = 0, **flt) -> list[dict]:
    """B-08: filtrlar — foydalanuvchi, amal (prefiks), obyekt turi, sana oralig'i, matn. Har yozuvda actor nomi."""
    limit = max(1, min(limit, 50))
    w, a = _audit_where(**flt)
    return [dict(r) for r in conn.execute(
        "SELECT l.*,COALESCE(u.username,'tizim') AS actor FROM (SELECT * FROM audit_logs" + w + " ORDER BY id DESC LIMIT ? OFFSET ?) l "
        "LEFT JOIN users u ON u.id=l.actor_id ORDER BY l.id DESC", (*a, limit, max(0, offset)))]


def audit_facets(conn) -> dict:
    return {"actions": [r[0] for r in conn.execute("SELECT DISTINCT substr(action,1,instr(action||'.','.')-1) FROM audit_logs ORDER BY 1")],
            "entities": [r[0] for r in conn.execute("SELECT DISTINCT entity_type FROM audit_logs ORDER BY 1")]}
