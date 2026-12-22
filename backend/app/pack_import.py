"""3 tilli (o'zbek lotin, o'zbek kirill, rus) rasmli savollar to'plamini «Biletlar - 2026» toifasiga yuklaydi.

Ishga tushirish:   python -m app.pack_import prava_content_only.zip
Zip ichida: questions.json va src/uploads/ (rasmlar). Har 10 ta savol (id tartibida) — bitta bilet.
Qayta ishga tushirish xavfsiz: mavjud savol va biletlar o'tkazib yuboriladi.
"""
import json
import posixpath
import sys
import zipfile

from .config import get_settings
from .db import connect, init_db, tx, utcnow
from .bank_import import _author
from .services import content, media as media_svc
from .services.common import normalize_uz

CATEGORY = "Biletlar - 2026"
PER_TICKET = 10
LANGS = {"lotin": "uz", "krill": "uz-cyrl", "rus": "ru"}
# Manbada rasm ko'rsatilmagan (default.jpg), lekin savolga mos rasm arxivda bor — ko'z bilan tekshirilgan.
IMAGE_FIX = {685: "quistion685.webp", 913: "question913.webp", 1064: "question1064.webp", 1065: "question1065.webp"}
# Rasmga tayanadi, lekin fayli arxivda yo'q.
NEEDS_IMAGE = {1039}


def normalize(x: dict) -> dict:
    """Manbadagi ikki xil tuzilmani (answers ro'yxati yoki til bo'yicha options) bitta ko'rinishga keltiradi."""
    q = x.get("questions") or x["question"]
    answers = x.get("answers") or [{lang: x["options"][lang][i] for lang in LANGS} for i in range(len(x["options"]["lotin"]))]
    keys = [chr(65 + i) for i in range(len(answers))]
    tr = {lang: {"text": q[lang].strip(), "options": {k: a[lang].strip() for k, a in zip(keys, answers)},
                 "explanation": ((x.get("izoh") or {}).get(lang) or "").strip()} for lang in LANGS}
    base = tr.pop("lotin")
    n = int(x["correct_answer"])
    if not 1 <= n <= len(keys):
        raise ValueError(f"#{x['id']}: to'g'ri javob raqami noto'g'ri")
    return {"text": base["text"], "options": [{"key": k, "text": base["options"][k]} for k in keys], "correct": [keys[n - 1]],
            "explanation": base["explanation"], "i18n": {LANGS[lang]: t for lang, t in tr.items()}}


def run(conn, media_dir: str, actor_id: int, zip_path: str) -> dict:
    z = zipfile.ZipFile(zip_path)
    items = sorted(json.loads(z.read("questions.json")), key=lambda x: x["id"])
    files = {posixpath.basename(n).strip(): n for n in z.namelist() if n.startswith("src/uploads/")}
    rep = {"questions_added": 0, "tickets_added": 0, "with_image": 0, "missing_image": [], "problems": []}
    with tx(conn):
        row = conn.execute("SELECT id FROM question_categories WHERE name=?", (CATEGORY,)).fetchone()
        cat_id = row[0] if row else conn.execute("INSERT INTO question_categories(name) VALUES (?)", (CATEGORY,)).lastrowid
    ids, media_ids = {}, {}
    for x in items:
        ref = f"bil2026:{x['id']}"
        row = conn.execute("SELECT id FROM questions WHERE source_ref=?", (ref,)).fetchone()
        if row:
            ids[x["id"]] = row[0]
            continue
        try:
            data = normalize(x)
            clean = content.validate_question({**data, "media": None, "reference": f"{CATEGORY}, #{x['id']}"}, conn)
        except Exception as e:  # noqa: BLE001
            rep["problems"].append(f"#{x['id']}: {getattr(e, 'message', e)}")
            continue
        clean["i18n"] = data["i18n"]
        name = posixpath.basename((x.get("imgUrl") or "").strip())
        name = IMAGE_FIX.get(x["id"], name)
        needs = 0
        if name in files and name != "default.jpg":   # default.jpg — umumiy bezak rasm, savolga biriktirilmaydi
            if name not in media_ids:
                media_ids[name] = media_svc.save(conn, media_dir, actor_id, name, z.read(files[name]))["id"]
            clean["media"] = media_svc.question_ref(conn, media_ids[name])
            rep["with_image"] += 1
        elif name and name != "default.jpg":
            rep["missing_image"].append(x["id"])
            needs = int(x["id"] in NEEDS_IMAGE)
        now = utcnow()
        with tx(conn):
            cur = conn.execute(
                "INSERT INTO questions(category_id,content,search_text,difficulty,status,created_by,created_at,updated_at,reviewed_at,reviewer_id,source_ref,needs_image) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (cat_id, json.dumps(clean, ensure_ascii=False), normalize_uz(clean["text"]), 2, "published", actor_id, now, now, now, actor_id, ref, needs))
        ids[x["id"]] = cur.lastrowid
        rep["questions_added"] += 1
    for start in range(0, len(items), PER_TICKET):
        number = start // PER_TICKET + 1
        qids = [ids[x["id"]] for x in items[start:start + PER_TICKET] if x["id"] in ids]
        if not qids or conn.execute("SELECT 1 FROM ticket_sets WHERE number=? AND category=?", (number, CATEGORY)).fetchone():
            continue
        now = utcnow()
        with tx(conn):
            cur = conn.execute("INSERT INTO ticket_sets(title,category,status,number,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                               (f"{number}-bilet", CATEGORY, "published", number, actor_id, now, now))
            conn.executemany("INSERT INTO ticket_questions(ticket_id,question_id,order_number) VALUES (?,?,?)",
                             [(cur.lastrowid, q, i) for i, q in enumerate(qids, 1)])
        rep["tickets_added"] += 1
    return rep


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Foydalanish: python -m app.pack_import prava_content_only.zip")
    cfg = get_settings()
    conn = connect(cfg.db_path)
    init_db(conn)
    r = run(conn, cfg.media_dir, _author(conn), sys.argv[1])
    print(f"Savollar: +{r['questions_added']}, biletlar: +{r['tickets_added']}, rasmli savollar: {r['with_image']}.")
    print(f"Arxivda rasmi yo'q savollar: {r['missing_image']}")
    for p in r["problems"]:
        print("Qo'shilmadi:", p)


if __name__ == "__main__":
    main()
