"""Rasmiy 2026 yil biletlar to'plamini (matn fayl) savollar bazasiga va biletlar bo'limiga yuklash.

Ishga tushirish:   python -m app.bank_import [--file data_src/avtotest_2026.txt] [--images PAPKA]
  * Har bir bilet «N-bilet» nomi va raqami bilan, savollar o'z tartibi/raqami bilan yoziladi (qayta ishga tushirish xavfsiz: mavjudlari o'tkazib yuboriladi).
  * Fayldagi matnda rasmlar yo'q. Rasmga tayanadigan savollar `needs_image` bilan belgilanadi; rasmlarni --images papkasidan (fayl nomi «bilet-savol.jpg»,
    masalan 12-5.jpg) yoki saytdagi «Bilet rasmlari» sahifasidan biriktirish mumkin.
  * Buzilgan (manbada o'qib bo'lmaydigan) savollar bazaga qo'shilmaydi va hisobotda ko'rsatiladi.
"""
import json
import os
import re
import sys

from .config import get_settings
from .db import connect, init_db, tx, utcnow
from .services import media as media_svc
from .services.common import need, normalize_uz

YEAR = 2026
CATEGORY = "2026 yil biletlari"
DEFAULT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_src", "avtotest_2026.txt")
_APOS = str.maketrans({"‘": "'", "’": "'", "ʻ": "'", "ʼ": "'", "`": "'", "´": "'"})
_FOOT = re.compile(r"^complexprogrammer\.uz/avtotest\s*·\s*\d+$")
_HDR = re.compile(r"^(\d+)-bilet$")
_Q = re.compile(r"^(\d{1,2})\.\s+(.*)$")
_OPT = re.compile(r"^(✔\s*)?([A-GАБВГДЕЖ])\)\s?(.*)$")
_IMG_HINT = re.compile(r"\b(ushbu|quyidagi|rasmda|shu joyda|shu holatda|shu vaziyatda|bu holatda|bu vaziyatda|ko'rsatilgan|ko'rsatkich|belgi(lar)?ning|belgisi|belgilar)\b"
                       r"|(qizil|ko'k|sariq|yashil|oq|qora)\s+(avtomobil|mototsikl|velosiped|avtobus)|\b[A-Z]\s+yo'nalish", re.I)


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.translate(_APOS)).strip()


def parse(text: str) -> dict:
    """-> {"tickets": [{"n": 1, "questions": [{"n":1,"text":..,"options":[(key,text)],"correct":key|None,"raw_ok":bool}]}], "problems": [...]}"""
    tickets, cur, q, opt = [], None, None, None
    for ln in text.replace("\r", "").split("\n")[5:]:
        ln = ln.strip()
        if not ln or _FOOT.match(ln):
            continue
        m = _HDR.match(ln)
        if m:
            cur = {"n": int(m[1]), "questions": []}; tickets.append(cur); q = opt = None
            continue
        if cur is None:
            continue
        m = _OPT.match(ln)
        if m and q is not None and len(q["opts"]) < 7:
            opt = [m[2], m[3], bool(m[1])]; q["opts"].append(opt)
            continue
        m = _Q.match(ln)
        last = cur["questions"][-1]["n"] if cur["questions"] else 0
        if m and last < int(m[1]) <= last + 3 and (q is None or q["opts"]):
            q = {"n": int(m[1]), "text": m[2], "opts": []}; cur["questions"].append(q); opt = None
            continue
        if opt is not None:
            opt[1] += " " + ln
        elif q is not None:
            q["text"] += " " + ln
    problems = []
    for t in tickets:
        keep = []
        for qq in t["questions"]:
            opts = [(chr(65 + i), clean(o[1])) for i, o in enumerate(qq["opts"])]
            marks = [i for i, o in enumerate(qq["opts"]) if o[2]]
            text_ = clean(qq["text"])
            why = None
            if not text_ or len(text_) < 8:
                why = "savol matni yo'q"
            elif not 2 <= len(opts) <= 7:
                why = f"variantlar soni noto'g'ri ({len(opts)})"
            elif len(marks) != 1:
                why = f"to'g'ri javob belgisi {len(marks)} ta"
            elif any(len(o[1]) < 1 or len(o[1]) > 500 for o in opts) or len(text_) > 2000:
                why = "variant yoki savol matni yaroqsiz"
            elif len(set(o[1] for o in opts)) != len(opts) and False:
                why = "variantlar takrorlangan"
            if why:
                problems.append({"ticket": t["n"], "question": qq["n"], "reason": why, "text": text_[:100]})
                continue
            keep.append({"n": qq["n"], "text": text_, "options": opts, "correct": opts[marks[0]][0]})
        t["questions"] = keep
    # manbada butunlay yo'qolgan savollar (10 tadan kam)
    for t in tickets:
        have = {x["n"] for x in t["questions"]}
        bad = {p["question"] for p in problems if p["ticket"] == t["n"]}
        for n in range(1, 11):
            if n not in have and n not in bad:
                problems.append({"ticket": t["n"], "question": n, "reason": "manba faylda yo'q", "text": ""})
    return {"tickets": tickets, "problems": sorted(problems, key=lambda p: (p["ticket"], p["question"]))}


def needs_image(text: str, options) -> bool:
    return bool(_IMG_HINT.search(text.translate(_APOS)) or any(_IMG_HINT.search(o[1].translate(_APOS)) for o in options))


def run_import(conn, actor_id: int, text: str | None = None) -> dict:
    """Bazaga yuklaydi (idempotent). Hisobot: nechta bilet/savol qo'shildi, nechtasi rasm kutmoqda, qaysilari buzilgan."""
    if text is None:
        with open(DEFAULT_FILE, encoding="utf-8") as f:
            text = f.read()
    data = parse(text)
    now = utcnow()
    added_q = added_t = 0
    with tx(conn):
        cat = conn.execute("SELECT id FROM question_categories WHERE name=?", (CATEGORY,)).fetchone()
        cat_id = cat[0] if cat else conn.execute("INSERT INTO question_categories(name) VALUES (?)", (CATEGORY,)).lastrowid
        for t in data["tickets"]:
            ids = []
            for qq in t["questions"]:
                ref = f"{YEAR}:{t['n']}:{qq['n']}"
                row = conn.execute("SELECT id FROM questions WHERE source_ref=?", (ref,)).fetchone()
                if row:
                    ids.append(row[0]); continue
                content = {"text": qq["text"], "options": [{"key": k, "text": v} for k, v in qq["options"]], "correct": [qq["correct"]],
                           "explanation": "", "media": None, "reference": f"{YEAR} yil, {t['n']}-bilet, {qq['n']}-savol"}
                ni = 1 if needs_image(qq["text"], qq["options"]) else 0
                cur = conn.execute("INSERT INTO questions(category_id,content,search_text,difficulty,status,created_by,created_at,updated_at,"
                                   "reviewed_at,reviewer_id,source_ref,needs_image) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                   (cat_id, json.dumps(content, ensure_ascii=False), normalize_uz(qq["text"]), 2, "published", actor_id, now, now, now, actor_id, ref, ni))
                ids.append(cur.lastrowid); added_q += 1
            if not ids:
                continue
            title = f"{t['n']}-bilet"
            tk = conn.execute("SELECT id FROM ticket_sets WHERE number=? AND category=?", (t["n"], str(YEAR))).fetchone()
            if tk:
                continue
            cur = conn.execute("INSERT INTO ticket_sets(title,category,status,number,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                               (title, str(YEAR), "published", t["n"], actor_id, now, now))
            conn.executemany("INSERT INTO ticket_questions(ticket_id,question_id,order_number) VALUES (?,?,?)",
                             [(cur.lastrowid, qid, i) for i, qid in enumerate(ids, 1)])
            added_t += 1
    total_q = conn.execute("SELECT COUNT(*) FROM questions WHERE source_ref LIKE ?", (f"{YEAR}:%",)).fetchone()[0]
    waiting = conn.execute("SELECT COUNT(*) FROM questions WHERE source_ref LIKE ? AND needs_image=1", (f"{YEAR}:%",)).fetchone()[0]
    return {"tickets_added": added_t, "questions_added": added_q, "tickets_total": len(data["tickets"]), "questions_total": total_q,
            "waiting_image": waiting, "problems": data["problems"]}


def attach_image(conn, ticket_number: int, question_number: int, media_id: int) -> dict:
    """Rasmni bilet savoliga biriktiradi (media allaqachon yuklangan bo'lishi kerak)."""
    row = conn.execute("SELECT id, content FROM questions WHERE source_ref=?", (f"{YEAR}:{ticket_number}:{question_number}",)).fetchone()
    need(row, 404, "not_found", f"{ticket_number}-bilet, {question_number}-savol topilmadi.")
    ref = media_svc.question_ref(conn, media_id)
    c = json.loads(row["content"]); c["media"] = ref
    with tx(conn):
        conn.execute("UPDATE questions SET content=?, needs_image=0, version=version+1, updated_at=? WHERE id=?", (json.dumps(c, ensure_ascii=False), utcnow(), row["id"]))
    return {"question_id": row["id"]}


def _author(conn) -> int:
    r = conn.execute("SELECT id FROM users WHERE role IN ('founder','developer') AND status='active' ORDER BY (role='founder') DESC, id LIMIT 1").fetchone()
    need(r, 409, "no_author", "Avval Boshqaruvchi yoki Dasturchi akkauntini yarating (setup.bat / python -m app.seed).")
    return r[0]


def main() -> None:
    args = sys.argv[1:]
    path = args[args.index("--file") + 1] if "--file" in args else DEFAULT_FILE
    cfg = get_settings()
    conn = connect(cfg.db_path)
    init_db(conn)
    uid = _author(conn)
    if not os.path.isfile(path):
        sys.exit(f"Savollar fayli topilmadi: {path}\nZip to'liq ochilganini tekshiring (backend/data_src/avtotest_2026.txt bo'lishi kerak) yoki --file bilan yo'l bering.")
    with open(path, encoding="utf-8") as f:
        rep = run_import(conn, uid, f.read())
    print(f"Biletlar: +{rep['tickets_added']} (jami {rep['tickets_total']}), savollar: +{rep['questions_added']} (bazada {rep['questions_total']}). "
          f"Rasm kutayotgan savollar: {rep['waiting_image']}.")
    if rep["problems"]:
        print(f"Manbada buzilgan/yo'q savollar: {len(rep['problems'])} ta (ular qo'shilmadi):")
        for p in rep["problems"]:
            print(f"  {p['ticket']}-bilet, {p['question']}-savol: {p['reason']}")
    if "--images" in args:
        folder = args[args.index("--images") + 1]
        done = bad = 0
        for fn in sorted(os.listdir(folder)):
            m = re.match(r"^(\d+)-(\d+)\.(jpe?g|png|webp|gif|mp4|webm)$", fn, re.I)
            if not m:
                continue
            try:
                with open(os.path.join(folder, fn), "rb") as f:
                    mid = media_svc.save(conn, cfg.media_dir, uid, fn, f.read())["id"]
                attach_image(conn, int(m[1]), int(m[2]), mid); done += 1
            except Exception as e:  # noqa: BLE001
                bad += 1; print(f"  {fn}: {getattr(e, 'message', e)}")
        print(f"Rasmlar biriktirildi: {done}, xato: {bad}.")


if __name__ == "__main__":
    main()
