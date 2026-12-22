"""Kontent: savol banki, test to'plamlari, topshiriqlar, darslar.

Publish qoidasi (spetsifikatsiya 17.1, Boshqaruvchi sozlaydi): ustoz kontenti 'pending' holatda Boshqaruvchi tasdig'ini kutadi;
`teacher_can_publish=1` bo'lsa ustoz mustaqil publish qiladi.
"""
import json
import sqlite3

from ..db import tx, utcnow
from ..errors import ServiceError
from . import i18n as i18n_svc, blocks as blocks_svc
from . import richtext, audit, media as media_svc, notify
from . import settings as sysset
from .common import like_escape, need, normalize_uz, page, parse_dt
from .teacher_scope import ensure_teacher_group, ensure_teacher_student

MAX_OPTIONS = 7


# ---------------------------------------------------------------- savollar

def _question_media(conn, value):
    """Savol media'si: media_assets identifikatori (int yoki {"id":..}). Eski '/api/v1/media/N' qatori ham qabul qilinadi."""
    if not value:
        return None
    if isinstance(value, str):
        tail = value.strip().rsplit("/", 1)[-1]
        need(value.strip().startswith("/api/v1/media/") and tail.isdigit(), 422, "validation",
             "Rasm/GIF/video avval yuklanishi kerak (tashqi havola qabul qilinmaydi).")
        value = int(tail)
    if conn is None:
        return value if isinstance(value, dict) else {"id": value}
    return media_svc.question_ref(conn, value)


def validate_question(content: dict, conn=None) -> dict:
    """Savol JSON tuzilmasini tekshiradi va tozalangan nusxani qaytaradi."""
    need(isinstance(content, dict), 422, "validation", "Savol ob'ekt bo'lishi kerak.")
    text = str(content.get("text", "")).strip()
    need(text, 422, "validation", "Savol matni kiritilmagan.")
    opts = content.get("options")
    need(isinstance(opts, list) and 2 <= len(opts) <= MAX_OPTIONS, 422, "validation",
         f"Variantlar soni 2 dan {MAX_OPTIONS} gacha bo'lishi kerak.")
    clean, keys = [], set()
    for o in opts:
        need(isinstance(o, dict), 422, "validation", "Variant noto'g'ri formatda.")
        k, t = str(o.get("key", "")).strip(), str(o.get("text", "")).strip()
        need(k and t, 422, "validation", "Har bir variantda key va text bo'lishi shart.")
        need(k not in keys, 422, "validation", f"Variant kaliti takrorlangan: {k}")
        keys.add(k)
        clean.append({"key": k, "text": t})
    correct = content.get("correct")
    need(isinstance(correct, list) and len(correct) == 1, 422, "validation", "Aynan bitta to'g'ri javob ko'rsatilishi kerak.")
    correct = [str(c) for c in correct]
    need(set(correct) <= keys and len(set(correct)) == len(correct), 422, "validation",
         "To'g'ri javob variantlar ichida bo'lishi kerak.")
    notes_in = content.get("option_notes") or {}
    need(isinstance(notes_in, dict), 422, "validation", "Variant izohlari noto'g'ri formatda.")
    notes = {str(k): str(v).strip()[:400] for k, v in notes_in.items() if str(k) in keys and str(v or "").strip()}
    return {"text": text, "options": clean, "correct": correct,
            "explanation": str(content.get("explanation") or "").strip(),
            "option_notes": notes,
            "i18n": i18n_svc.clean(content.get("i18n"), len(clean)),
            "media": _question_media(conn, content.get("media")),
            "reference": (str(content.get("reference") or "").strip()[:300]) or None}


def _can_publish(conn, role: str) -> bool:
    return role == "founder" or sysset.get(conn, "teacher_can_publish") == "1"


def _q_row(r, include_correct=True) -> dict:
    c = json.loads(r["content"])
    d = {"id": r["id"], "category_id": r["category_id"], "difficulty": r["difficulty"], "status": r["status"],
         "version": r["version"], "created_by": r["created_by"], "text": c["text"], "reference": c.get("reference"),
         "reviewer_id": r["reviewer_id"], "reviewed_at": r["reviewed_at"], "review_required": bool(r["review_required"]), "options": c["options"],
         "media": c.get("media")}
    if include_correct:
        d["correct"] = c["correct"]; d["explanation"] = c.get("explanation", ""); d["option_notes"] = c.get("option_notes") or {}
        d["i18n"] = c.get("i18n") or {}
    return d


def create_category(conn, actor_id: int, name: str, parent_id: int | None = None) -> dict:
    need((name or "").strip(), 422, "validation", "Toifa nomi kiritilmagan.")
    with tx(conn):
        try:
            cur = conn.execute("INSERT INTO question_categories(name,parent_id) VALUES (?,?)", (name.strip(), parent_id))
        except sqlite3.IntegrityError:
            raise ServiceError(409, "conflict", "Bunday toifa mavjud yoki ota-toifa noto'g'ri.")
        audit.log(conn, actor_id, "question_category.create", "question_category", cur.lastrowid, after={"name": name})
    return {"id": cur.lastrowid}


def list_categories(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT c.id,c.name,c.parent_id,"
        " (SELECT COUNT(*) FROM questions q WHERE q.category_id=c.id AND q.status='published') AS published_questions "
        "FROM question_categories c WHERE c.status='active' ORDER BY c.id")]


def create_question(conn, actor_id: int, category_id: int | None, content: dict, difficulty: int = 1) -> dict:
    clean = validate_question(content, conn)
    need(difficulty in (1, 2, 3), 422, "validation", "Qiyinlik 1, 2 yoki 3 bo'lishi kerak.")
    now = utcnow()
    with tx(conn):
        if category_id is not None:
            need(conn.execute("SELECT 1 FROM question_categories WHERE id=?", (category_id,)).fetchone(),
                 404, "not_found", "Toifa topilmadi.")
        cur = conn.execute("INSERT INTO questions(category_id,content,search_text,difficulty,created_by,created_at,updated_at)"
                           " VALUES (?,?,?,?,?,?,?)",
                           (category_id, json.dumps(clean, ensure_ascii=False), normalize_uz(clean["text"]),
                            difficulty, actor_id, now, now))
        audit.log(conn, actor_id, "question.create", "question", cur.lastrowid, after={"category_id": category_id})
    return {"id": cur.lastrowid, "status": "draft"}


def _load_question(conn, qid: int):
    r = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
    need(r, 404, "not_found", "Savol topilmadi.")
    return r


def update_question(conn, actor_id: int, role: str, qid: int, content: dict | None = None,
                    category_id: int | None = None, difficulty: int | None = None) -> dict:
    with tx(conn):
        r = _load_question(conn, qid)
        _not_trashed(r)
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Faqat o'zingiz yaratgan savolni tahrirlay olasiz.")
            need(r["status"] in ("draft", "pending"), 409, "conflict", "Nashr qilingan savolni faqat Boshqaruvchi tahrirlaydi.")
        clean = validate_question(content, conn) if content is not None else json.loads(r["content"])
        if content is not None and "i18n" not in content:       # muharrir tarjimalarni yubormaydi: variantlar soni o'zgarmagan bo'lsa saqlanadi
            old = json.loads(r["content"]).get("i18n") or {}
            if old and all(len(v["options"]) == len(clean["options"]) for v in old.values()):
                clean["i18n"] = old
        new_status = r["status"]
        if r["status"] == "pending":
            new_status = "draft"
        conn.execute("UPDATE questions SET content=?, search_text=?, category_id=?, difficulty=?, status=?, version=version+1,"
                     " updated_at=? WHERE id=?",
                     (json.dumps(clean, ensure_ascii=False), normalize_uz(clean["text"]),
                      category_id if category_id is not None else r["category_id"],
                      difficulty if difficulty in (1, 2, 3) else r["difficulty"], new_status, utcnow(), qid))
        audit.log(conn, actor_id, "question.update", "question", qid, before={"version": r["version"]},
                  after={"version": r["version"] + 1})
    return {"id": qid}


def _not_trashed(r) -> None:
    need(r["deleted_at"] is None, 409, "conflict", "Element korzinkada. Avval uni tiklang.")


def set_question_status(conn, actor_id: int, role: str, qid: int, status: str) -> dict:
    need(status in ("pending", "published", "archived", "draft"), 422, "validation", "Noto'g'ri holat.")
    with tx(conn):
        r = _load_question(conn, qid)
        _not_trashed(r)
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Bu savol sizga tegishli emas.")
            need(status in ("pending", "published", "draft"), 403, "forbidden", "Arxivlash faqat Boshqaruvchi uchun.")
            if status == "published":
                need(_can_publish(conn, role), 403, "approval_required", "Nashr qilish uchun Boshqaruvchi tasdig'i kerak.")
        conn.execute("UPDATE questions SET status=?, updated_at=? WHERE id=?", (status, utcnow(), qid))
        if status == "published" and role == "founder":   # tekshiruvchi va tasdiqlash sanasi (hujjat 20.5)
            conn.execute("UPDATE questions SET reviewer_id=?, reviewed_at=?, review_required=0 WHERE id=?", (actor_id, utcnow(), qid))
        audit.log(conn, actor_id, f"question.{status}", "question", qid, before={"status": r["status"]}, after={"status": status})
        if status == "pending":
            _notify_founders(conn, "Savol tasdig'ini kutmoqda", f"Savol #{qid} ko'rib chiqishni kutyapti.")
    return {"id": qid, "status": status}


def _notify_founders(conn, title: str, body: str) -> None:
    ids = [r[0] for r in conn.execute("SELECT id FROM users WHERE role='founder' AND status='active'")]
    notify.push(conn, ids, title, body)


def list_questions(conn, role: str, user_id: int, status: str | None = None, category_id: int | None = None,
                   q: str | None = None, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    where, args = ["deleted_at IS NULL"], []
    if role != "founder":   # ustoz: nashr qilingan + o'zining qoralamalari
        where.append("(status='published' OR created_by=?)"); args.append(user_id)
    if status:
        where.append("status=?"); args.append(status)
    if category_id:
        where.append("category_id=?"); args.append(category_id)
    if q and q.strip():
        where.append("search_text LIKE ? ESCAPE '\\'"); args.append(f"%{like_escape(normalize_uz(q))}%")
    sql = "SELECT * FROM questions" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ? OFFSET ?"
    return [_q_row(r) for r in conn.execute(sql, (*args, limit, offset))]


def import_questions(conn, actor_id: int, items: list, category_id: int | None = None,
                     publish: bool = False, role: str = "founder") -> dict:
    """JSON import: hammasi yoki hech narsa. Xatolar qator raqami bilan qaytariladi."""
    need(isinstance(items, list) and items, 422, "validation", "Import uchun savollar ro'yxati kerak.")
    need(len(items) <= 500, 422, "validation", "Bir martada ko'pi bilan 500 ta savol import qilinadi.")
    errors, cleaned = [], []
    for i, it in enumerate(items, 1):
        try:
            cleaned.append((validate_question(it, conn), int(it.get("difficulty", 1)) if isinstance(it, dict) else 1,
                            it.get("category_id", category_id) if isinstance(it, dict) else category_id))
        except ServiceError as e:
            errors.append({"row": i, "error": e.message})
    if errors:
        raise ServiceError(422, "import_failed", "Importda xatolar: " + "; ".join(f"#{e['row']}: {e['error']}" for e in errors[:5]))
    status = "published" if publish and _can_publish(conn, role) else "draft"
    now = utcnow()
    with tx(conn):
        for clean, diff, cat in cleaned:
            conn.execute("INSERT INTO questions(category_id,content,search_text,difficulty,status,created_by,created_at,updated_at)"
                         " VALUES (?,?,?,?,?,?,?,?)",
                         (cat, json.dumps(clean, ensure_ascii=False), normalize_uz(clean["text"]),
                          diff if diff in (1, 2, 3) else 1, status, actor_id, now, now))
        audit.log(conn, actor_id, "question.import", "question", None, after={"count": len(cleaned), "status": status})
    return {"imported": len(cleaned), "status": status}


# ---------------------------------------------------------------- testlar

def _test_row(r) -> dict:
    return dict(r)


def create_test(conn, actor_id: int, title: str, question_ids: list[int], description: str | None = None,
                category_id: int | None = None, mode: str = "practice", time_limit_seconds: int | None = None,
                shuffle_options: bool = True, is_public: bool = False) -> dict:
    need((title or "").strip(), 422, "validation", "Test nomi kiritilmagan.")
    need(mode in ("practice", "exam"), 422, "validation", "Rejim noto'g'ri.")
    need(time_limit_seconds is None or time_limit_seconds > 0, 422, "validation", "Vaqt chegarasi 0 dan katta bo'lishi kerak.")
    now = utcnow()
    with tx(conn):
        cur = conn.execute("INSERT INTO test_collections(title,description,category_id,mode,time_limit_seconds,"
                           "shuffle_options,is_public,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (title.strip(), description, category_id, mode, time_limit_seconds,
                            1 if shuffle_options else 0, 1 if is_public else 0, actor_id, now, now))
        _set_test_questions(conn, cur.lastrowid, question_ids)
        audit.log(conn, actor_id, "test.create", "test", cur.lastrowid, after={"title": title, "questions": len(question_ids)})
    return {"id": cur.lastrowid, "status": "draft"}


def _set_test_questions(conn, test_id: int, question_ids: list[int]) -> None:
    need(isinstance(question_ids, list), 422, "validation", "Savollar ro'yxati kerak.")
    need(len(set(question_ids)) == len(question_ids), 422, "validation", "Savollar takrorlangan.")
    for qid in question_ids:
        need(conn.execute("SELECT 1 FROM questions WHERE id=?", (qid,)).fetchone(), 404, "not_found", f"Savol #{qid} topilmadi.")
    conn.execute("DELETE FROM test_questions WHERE test_id=?", (test_id,))
    conn.executemany("INSERT INTO test_questions(test_id,question_id,position) VALUES (?,?,?)",
                     [(test_id, q, i) for i, q in enumerate(question_ids, 1)])


def _load_test(conn, tid: int):
    r = conn.execute("SELECT * FROM test_collections WHERE id=?", (tid,)).fetchone()
    need(r, 404, "not_found", "Test topilmadi.")
    return r


def update_test(conn, actor_id: int, role: str, tid: int, **fields) -> dict:
    allowed = {"title", "description", "category_id", "mode", "time_limit_seconds", "shuffle_options", "is_public"}
    with tx(conn):
        r = _load_test(conn, tid)
        _not_trashed(r)
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Faqat o'z testingizni tahrirlay olasiz.")
            need(r["status"] in ("draft", "pending"), 409, "conflict", "Nashr qilingan testni faqat Boshqaruvchi tahrirlaydi.")
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed and v is not None:
                sets.append(f"{k}=?"); args.append(int(v) if isinstance(v, bool) else v)
        if "question_ids" in fields and fields["question_ids"] is not None:
            _set_test_questions(conn, tid, fields["question_ids"])
        status = "draft" if r["status"] == "pending" else r["status"]
        conn.execute(f"UPDATE test_collections SET {', '.join(sets + ['status=?', 'updated_at=?'])} WHERE id=?",
                     (*args, status, utcnow(), tid))
        audit.log(conn, actor_id, "test.update", "test", tid)
    return {"id": tid}


def set_test_status(conn, actor_id: int, role: str, tid: int, status: str) -> dict:
    need(status in ("draft", "pending", "published", "archived"), 422, "validation", "Noto'g'ri holat.")
    with tx(conn):
        r = _load_test(conn, tid)
        _not_trashed(r)
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Bu test sizga tegishli emas.")
            need(status != "archived", 403, "forbidden", "Arxivlash faqat Boshqaruvchi uchun.")
            if status == "published":
                need(_can_publish(conn, role), 403, "approval_required", "Nashr qilish uchun Boshqaruvchi tasdig'i kerak.")
        if status in ("pending", "published"):
            n = conn.execute("SELECT COUNT(*) FROM test_questions WHERE test_id=?", (tid,)).fetchone()[0]
            need(n > 0, 422, "validation", "Testda kamida bitta savol bo'lishi kerak.")
            bad = conn.execute("SELECT COUNT(*) FROM test_questions tq JOIN questions q ON q.id=tq.question_id "
                               "WHERE tq.test_id=? AND q.status!='published'", (tid,)).fetchone()[0]
            if status == "published":
                need(bad == 0, 422, "validation", f"Testda nashr qilinmagan savollar bor ({bad} ta). Avval ularni tasdiqlang.")
        conn.execute("UPDATE test_collections SET status=?, updated_at=? WHERE id=?", (status, utcnow(), tid))
        audit.log(conn, actor_id, f"test.{status}", "test", tid, before={"status": r["status"]}, after={"status": status})
        if status == "pending":
            _notify_founders(conn, "Test tasdig'ini kutmoqda", f"«{r['title']}» ko'rib chiqishni kutyapti.")
    return {"id": tid, "status": status}


def list_tests(conn, role: str, user_id: int, status: str | None = None, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    where, args = ["t.deleted_at IS NULL"], []
    if role != "founder":
        where.append("(t.status='published' OR t.created_by=?)"); args.append(user_id)
    if status:
        where.append("t.status=?"); args.append(status)
    sql = ("SELECT t.*, (SELECT COUNT(*) FROM test_questions tq WHERE tq.test_id=t.id) AS question_count FROM test_collections t"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY t.id DESC LIMIT ? OFFSET ?")
    return [_test_row(r) for r in conn.execute(sql, (*args, limit, offset))]


def get_test(conn, tid: int) -> dict:
    t = dict(_load_test(conn, tid))
    t["questions"] = [_q_row(r) for r in conn.execute(
        "SELECT q.* FROM test_questions tq JOIN questions q ON q.id=tq.question_id WHERE tq.test_id=? ORDER BY tq.position", (tid,))]
    return t


def assign_test(conn, actor_id: int, role: str, test_id: int, target_type: str, target_id: int,
                start_at: str, deadline_at: str, attempts_limit: int = 1, pass_percent: int = 60) -> dict:
    need(target_type in ("group", "student"), 422, "validation", "Maqsad turi 'group' yoki 'student' bo'lishi kerak.")
    sa, da = parse_dt(start_at, "Boshlanish vaqti"), parse_dt(deadline_at, "Tugash vaqti")
    need(da > sa, 422, "validation", "Tugash vaqti boshlanishdan keyin bo'lishi kerak.")
    need(isinstance(attempts_limit, int) and attempts_limit >= 1, 422, "validation", "Urinishlar soni kamida 1.")
    need(isinstance(pass_percent, int) and 1 <= pass_percent <= 100, 422, "validation", "O'tish foizi 1 dan 100 gacha.")
    with tx(conn):
        t = _load_test(conn, test_id)
        need(t["status"] == "published", 409, "conflict", "Faqat nashr qilingan testni topshiriq qilib berish mumkin.")
        if target_type == "group":
            need(conn.execute("SELECT 1 FROM groups WHERE id=?", (target_id,)).fetchone(), 404, "not_found", "Guruh topilmadi.")
            if role == "teacher":
                ensure_teacher_group(conn, actor_id, target_id)
            students = [r[0] for r in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (target_id,))]
        else:
            need(conn.execute("SELECT 1 FROM students WHERE user_id=?", (target_id,)).fetchone(), 404, "not_found", "O'quvchi topilmadi.")
            if role == "teacher":
                ensure_teacher_student(conn, actor_id, target_id)
            students = [target_id]
        cur = conn.execute("INSERT INTO test_assignments(test_id,target_type,target_id,start_at,deadline_at,attempts_limit,"
                           "pass_percent,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                           (test_id, target_type, target_id, sa, da, attempts_limit, pass_percent, actor_id, utcnow()))
        notify.push(conn, students, "Yangi test topshirig'i", f"«{t['title']}» testini muddatgacha topshiring.")
        audit.log(conn, actor_id, "test.assign", "assignment", cur.lastrowid,
                  after={"test_id": test_id, "target": f"{target_type}:{target_id}", "students": len(students)})
    return {"id": cur.lastrowid, "students_notified": len(students)}


# ---------------------------------------------------------------- darslar

def _check_mini_test(conn, tid):
    if tid is not None:
        need(conn.execute("SELECT 1 FROM test_collections WHERE id=?", (tid,)).fetchone(), 422, "validation", "Mini-test topilmadi.")


MAX_MINI = 50
_STATUS_OF_LESSON = {"published": "published", "pending": "pending", "archived": "archived"}


def _clean_mini(conn, items):
    """Darsning ichki mini-test savollarini tekshiradi: [{id?, content, difficulty?}] -> [(id|None, tozalangan, qiyinlik)]."""
    if items is None:
        return None
    need(isinstance(items, list) and len(items) <= MAX_MINI, 422, "validation", f"Mini-testda ko'pi bilan {MAX_MINI} ta savol bo'lishi mumkin.")
    out = []
    for it in items:
        need(isinstance(it, dict), 422, "validation", "Mini-test savoli noto'g'ri formatda.")
        diff = it.get("difficulty") if it.get("difficulty") in (1, 2, 3) else 1
        qid = it.get("id")
        need(qid is None or (isinstance(qid, int) and not isinstance(qid, bool)), 422, "validation", "Savol identifikatori noto'g'ri.")
        out.append((qid, validate_question(it.get("content"), conn), diff))
    return out


def _cascade_mini(conn, lid: int) -> None:
    """Darsning mini-testi (va uning savollari) holati darsning holatiga ergashadi: dars nashr qilinsa — mini-test ham ochiq testlarda chiqadi."""
    lesson = conn.execute("SELECT status FROM lessons WHERE id=?", (lid,)).fetchone()
    t = conn.execute("SELECT id FROM test_collections WHERE lesson_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 1", (lid,)).fetchone()
    if not lesson or not t:
        return
    st = _STATUS_OF_LESSON.get(lesson["status"], "draft")
    now = utcnow()
    conn.execute("UPDATE questions SET status=?, updated_at=? WHERE id IN (SELECT question_id FROM test_questions WHERE test_id=?) AND deleted_at IS NULL", (st, now, t["id"]))
    conn.execute("UPDATE test_collections SET status=?, is_public=1, updated_at=? WHERE id=?", (st, now, t["id"]))


def _sync_mini(conn, actor_id: int, lid: int, items) -> None:
    if items is None:
        return
    with tx(conn):
        lesson = conn.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
        t = conn.execute("SELECT * FROM test_collections WHERE lesson_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 1", (lid,)).fetchone()
        if not items:
            if t:
                conn.execute("UPDATE test_collections SET status='archived', updated_at=? WHERE id=?", (utcnow(), t["id"]))
                if lesson["mini_test_id"] == t["id"]:
                    conn.execute("UPDATE lessons SET mini_test_id=NULL WHERE id=?", (lid,))
            return
        now = utcnow()
        title = f"{lesson['title']} — mini-test"
        if t:
            tid = t["id"]
            conn.execute("UPDATE test_collections SET title=?, updated_at=? WHERE id=?", (title, now, tid))
        else:
            tid = conn.execute("INSERT INTO test_collections(title,mode,shuffle_options,is_public,lesson_id,created_by,created_at,updated_at)"
                               " VALUES (?,?,?,?,?,?,?,?)", (title, "practice", 1, 1, lid, actor_id, now, now)).lastrowid
        own = {r[0] for r in conn.execute("SELECT question_id FROM test_questions WHERE test_id=?", (tid,))}
        ids = []
        for qid, clean, diff in items:
            raw = json.dumps(clean, ensure_ascii=False)
            if qid in own:
                conn.execute("UPDATE questions SET content=?, search_text=?, difficulty=?, version=version+1, updated_at=? WHERE id=?", (raw, normalize_uz(clean["text"]), diff, now, qid))
            else:
                qid = conn.execute("INSERT INTO questions(category_id,content,search_text,difficulty,created_by,created_at,updated_at) VALUES (NULL,?,?,?,?,?,?)",
                                   (raw, normalize_uz(clean["text"]), diff, actor_id, now, now)).lastrowid
            ids.append(qid)
        for gone in own - set(ids):
            conn.execute("UPDATE questions SET status='archived', updated_at=? WHERE id=?", (now, gone))
        _set_test_questions(conn, tid, ids)
        conn.execute("UPDATE lessons SET mini_test_id=? WHERE id=?", (tid, lid))
        conn.execute("UPDATE test_collections SET status='draft' WHERE id=? AND status='archived'", (tid,))
        _cascade_mini(conn, lid)
        audit.log(conn, actor_id, "lesson.mini_test", "lesson", lid, after={"questions": len(ids)})


def mini_questions(conn, lid: int) -> list[dict]:
    t = conn.execute("SELECT id FROM test_collections WHERE lesson_id=? AND status!='archived' AND deleted_at IS NULL ORDER BY id DESC LIMIT 1", (lid,)).fetchone()
    if not t:
        return []
    rows = conn.execute("SELECT q.* FROM test_questions tq JOIN questions q ON q.id=tq.question_id WHERE tq.test_id=? ORDER BY tq.position", (t["id"],)).fetchall()
    return [{"id": q["id"], "difficulty": q["difficulty"], "content": json.loads(q["content"])} for q in rows]


def create_lesson(conn, actor_id: int, title: str, body: str = "", category: str | None = None,
                  description: str | None = None, media_ids: list[int] | None = None, mini_test_id: int | None = None,
                  blocks: list | None = None, mini_questions: list | None = None) -> dict:
    mini = _clean_mini(conn, mini_questions)
    raw_blocks = None
    if blocks is not None:
        raw_blocks, body, ids = blocks_svc.prepare(conn, blocks)
        need((title or "").strip() and (body.strip() or ids), 422, "validation", "Dars sarlavhasi va mazmuni kiritilishi shart.")
    else:
        body = richtext.prepare(body)
        need((title or "").strip() and richtext.plain_text(body).strip(), 422, "validation", "Dars sarlavhasi va matni kiritilishi shart.")
        ids = media_svc.check_ids(conn, media_ids or [])
    _check_mini_test(conn, mini_test_id)
    now = utcnow()
    with tx(conn):
        cur = conn.execute("INSERT INTO lessons(category,title,description,body,blocks,mini_test_id,created_by,created_at,updated_at)"
                           " VALUES (?,?,?,?,?,?,?,?,?)", (category, title.strip(), description, body, raw_blocks, mini_test_id, actor_id, now, now))
        media_svc.set_links(conn, "lesson", cur.lastrowid, ids)
        audit.log(conn, actor_id, "lesson.create", "lesson", cur.lastrowid, after={"title": title})
    _sync_mini(conn, actor_id, cur.lastrowid, mini)
    return {"id": cur.lastrowid, "status": "draft"}


def update_lesson(conn, actor_id: int, role: str, lid: int, media_ids: list[int] | None = None, blocks: list | None = None,
                  mini_questions: list | None = None, **fields) -> dict:
    mini = _clean_mini(conn, mini_questions)
    allowed = {"title", "body", "category", "description", "mini_test_id", "blocks"}
    block_ids = None
    if blocks is not None:
        fields["blocks"], fields["body"], block_ids = blocks_svc.prepare(conn, blocks)
        need(fields["body"].strip() or block_ids, 422, "validation", "Dars mazmuni bo'sh bo'lmasligi kerak.")
    elif fields.get("body") is not None:
        fields["body"] = richtext.prepare(fields["body"])
        need(richtext.plain_text(fields["body"]).strip(), 422, "validation", "Dars matni bo'sh bo'lmasligi kerak.")
    _check_mini_test(conn, fields.get("mini_test_id"))
    ids = block_ids if block_ids is not None else (media_svc.check_ids(conn, media_ids) if media_ids is not None else None)
    with tx(conn):
        r = conn.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
        _not_trashed(r)
        need(r, 404, "not_found", "Dars topilmadi.")
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Faqat o'z darsingizni tahrirlay olasiz.")
            need(r["status"] in ("draft", "pending"), 409, "conflict", "Nashr qilingan darsni faqat Boshqaruvchi tahrirlaydi.")
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed and v is not None:
                sets.append(f"{k}=?"); args.append(v)
        status = "draft" if r["status"] == "pending" else r["status"]
        conn.execute(f"UPDATE lessons SET {', '.join(sets + ['status=?', 'updated_at=?'])} WHERE id=?", (*args, status, utcnow(), lid))
        if ids is not None:
            media_svc.set_links(conn, "lesson", lid, ids)
        audit.log(conn, actor_id, "lesson.update", "lesson", lid)
    _sync_mini(conn, actor_id, lid, mini)
    if mini is None and fields.get("title"):
        conn.execute("UPDATE test_collections SET title=? WHERE lesson_id=? AND deleted_at IS NULL", (f"{fields['title'].strip()} — mini-test", lid))
    return {"id": lid}


def set_lesson_status(conn, actor_id: int, role: str, lid: int, status: str) -> dict:
    need(status in ("draft", "pending", "published", "archived"), 422, "validation", "Noto'g'ri holat.")
    with tx(conn):
        r = conn.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
        _not_trashed(r)
        need(r, 404, "not_found", "Dars topilmadi.")
        if role != "founder":
            need(r["created_by"] == actor_id, 403, "forbidden", "Bu dars sizga tegishli emas.")
            need(status != "archived", 403, "forbidden", "Arxivlash faqat Boshqaruvchi uchun.")
            if status == "published":
                need(_can_publish(conn, role), 403, "approval_required", "Nashr qilish uchun Boshqaruvchi tasdig'i kerak.")
        conn.execute("UPDATE lessons SET status=?, updated_at=? WHERE id=?", (status, utcnow(), lid))
        _cascade_mini(conn, lid)
        audit.log(conn, actor_id, f"lesson.{status}", "lesson", lid, before={"status": r["status"]}, after={"status": status})
        if status == "pending":
            _notify_founders(conn, "Dars tasdig'ini kutmoqda", f"«{r['title']}» ko'rib chiqishni kutyapti.")
    return {"id": lid, "status": status}


def get_lesson(conn, lid: int) -> dict:
    r = conn.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
    need(r, 404, "not_found", "Dars topilmadi.")
    d = blocks_svc.present_row(conn, dict(r), "lesson", lid)
    d.pop("media_path", None)
    d["group_ids"] = [x[0] for x in conn.execute("SELECT group_id FROM lesson_assignments WHERE lesson_id=?", (lid,))]
    d["mini_questions"] = mini_questions(conn, lid)
    return d


def assign_lesson(conn, actor_id: int, role: str, lid: int, group_ids: list[int]) -> dict:
    need(isinstance(group_ids, list) and group_ids, 422, "validation", "Kamida bitta guruh tanlang.")
    with tx(conn):
        r = conn.execute("SELECT * FROM lessons WHERE id=?", (lid,)).fetchone()
        _not_trashed(r)
        need(r, 404, "not_found", "Dars topilmadi.")
        need(r["status"] == "published", 409, "conflict", "Faqat nashr qilingan darsni guruhga biriktirish mumkin.")
        for gid in group_ids:
            need(conn.execute("SELECT 1 FROM groups WHERE id=?", (gid,)).fetchone(), 404, "not_found", f"Guruh #{gid} topilmadi.")
            if role == "teacher":
                ensure_teacher_group(conn, actor_id, gid)
            if not conn.execute("INSERT OR IGNORE INTO lesson_assignments(lesson_id,group_id) VALUES (?,?)", (lid, gid)).rowcount:
                continue                                   # allaqachon biriktirilgan: qayta xabar yuborilmaydi
            students = [x[0] for x in conn.execute("SELECT student_id FROM group_members WHERE group_id=? AND left_at IS NULL", (gid,))]
            notify.push(conn, students, "Yangi dars", f"«{r['title']}» darsi ochildi.")
        audit.log(conn, actor_id, "lesson.assign", "lesson", lid, after={"groups": group_ids})
    return {"id": lid, "groups": group_ids}


def list_lessons(conn, role: str, user_id: int, status: str | None = None, limit=20, offset=0) -> list[dict]:
    limit, offset = page(limit, offset)
    where, args = ["deleted_at IS NULL"], []
    if role != "founder":
        where.append("(status='published' OR created_by=?)"); args.append(user_id)
    if status:
        where.append("status=?"); args.append(status)
    sql = ("SELECT id,category,title,description,status,created_by,updated_at FROM lessons"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ? OFFSET ?")
    return [dict(r) for r in conn.execute(sql, (*args, limit, offset))]
