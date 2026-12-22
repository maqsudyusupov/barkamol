"""«Prava-Tezkor» kontent paketini (prava-content.zip) Barkamol bazasiga yuklash: ESKI KONTENT HAMMASI O'CHIRILADI, paket mazmuni tartib bilan yoziladi.

Ishga tushirish (xizmat to'xtatilgan bo'lsin):
  python -m app.prava_import PAKET.zip                 # quruq sinov: nima o'chishi va nima qo'shilishi ko'rsatiladi, HECH NARSA O'ZGARMAYDI
  python -m app.prava_import PAKET.zip --yes           # haqiqiy yuklash (avval ikkala baza zaxiralanadi)
  python -m app.prava_import PAKET.zip --yes --force   # akkaunt bazasida urinish/topshiriq bor bo'lsa ham (ularga bog'liq yozuvlar tozalanadi)
  python -m app.prava_import PAKET.zip --yes --attach-candidates   # nomzod rasmlarni ham biriktirish (paketdagi manifest ro'yxatiga qarang)

Nima o'chadi (kontent bazasi): savollar, toifalar, testlar, biletlar, darslar, materiallar, yo'l belgilari va ularga tegishli media.
Nima SAQLANADI: akkauntlar, o'quvchi natijalari/tarixi (urinishlar o'z nusxasiga ega), moliya, Yordam sahifasi, imtihon profillari (faqat tanlov qoidalari tozalanadi),
avatar/popup/e'lon rasmlari.
Natija: 8 mavzu, 1120 savol (3 tilda: o'zbek lotin asosiy, kirill va rus tarjima), 56 ta bilet (20 savoldan), 91 ta yo'l belgisi. Rasmi yo'q savollarga default.jpg qo'yiladi.
Qayta ishga tushirish xavfsiz: har safar kontent paketdan toza qayta quriladi.
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile
import hashlib

from .config import get_settings
from .db import connect, init_db, tx, utcnow
from .services import i18n as i18n_svc, media as media_svc
from .services.common import need, normalize_uz
from .services.content import validate_question

PACK_FORMAT = "barkamol-prava-pack"
TICKET_CATEGORY = "Tezkor biletlar"
SOURCE_PREFIX = "prava:"


class ImportError_(Exception):
    pass


def _fail(msg: str):
    raise ImportError_(msg)


def _read_pack(zip_path: str):
    if not zipfile.is_zipfile(zip_path):
        _fail("Bu zip fayl emas yoki buzilgan.")
    z = zipfile.ZipFile(zip_path)
    names = set(z.namelist())
    for n in names:
        if n.startswith("/") or ".." in n.replace("\\", "/").split("/"):
            _fail("Paket ichida xavfli yo'l bor.")
    for need_ in ("manifest.json", "questions.json", "road_signs.json", "images/default.jpg"):
        if need_ not in names:
            _fail(f"Paketda {need_} yo'q — bu Prava kontent paketi emas.")
    man = json.loads(z.read("manifest.json"))
    if man.get("format") != PACK_FORMAT or man.get("format_version") != 1:
        _fail("Paket formati qo'llab-quvvatlanmaydi.")
    qd = json.loads(z.read("questions.json"))
    sd = json.loads(z.read("road_signs.json"))
    return z, names, man, qd, sd


def _check_pack(names, qd, sd) -> list[str]:
    """Yuklashdan OLDIN to'liq tekshiruv: bitta xato ham bo'lsa hech narsa o'zgarmaydi."""
    errs = []
    topics = {t["key"] for t in qd["topics"]}
    ids = set()
    for q in qd["questions"]:
        i = q["id"]
        if i in ids:
            errs.append(f"savol {i}: takrorlangan id")
        ids.add(i)
        n = len(q["options"])
        if not 2 <= n <= 7:
            errs.append(f"savol {i}: variantlar soni {n}")
        if not (isinstance(q["correct"], int) and 1 <= q["correct"] <= n):
            errs.append(f"savol {i}: to'g'ri javob raqami noto'g'ri")
        if q["topic"] not in topics:
            errs.append(f"savol {i}: noma'lum mavzu {q['topic']}")
        for k in ("image", "image_candidate"):
            if q.get(k) and "images/" + q[k] not in names:
                errs.append(f"savol {i}: rasm fayli yo'q ({q[k]})")
        for lang in ("lotin", "krill", "rus"):
            if not q["text"].get(lang) or any(not o.get(lang) for o in q["options"]):
                errs.append(f"savol {i}: {lang} matni to'liq emas")
    cats = {c["key"] for c in sd["categories"]}
    for s in sd["signs"]:
        if s["category"] not in cats:
            errs.append(f"belgi {s['number']}: noma'lum guruh")
    return errs


def _plan(conn, qd, sd, man) -> dict:
    one = lambda sql: conn.execute(sql).fetchone()[0]
    return {
        "o'chadi": {"savollar": one("SELECT COUNT(*) FROM questions"), "toifalar": one("SELECT COUNT(*) FROM question_categories"),
                    "testlar": one("SELECT COUNT(*) FROM test_collections"), "biletlar": one("SELECT COUNT(*) FROM ticket_sets"),
                    "darslar": one("SELECT COUNT(*) FROM lessons"), "materiallar": one("SELECT COUNT(*) FROM materials"),
                    "yo'l belgilari": one("SELECT COUNT(*) FROM road_signs")},
        "qo'shiladi": {"savollar": len(qd["questions"]), "mavzular": len(qd["topics"]), "biletlar": len({q["ticket"] for q in qd["questions"]}),
                       "yo'l belgilari": len(sd["signs"]), "rasmlar": man["counts"]["images"]},
        "akkaunt bazasidagi bog'liq ma'lumot": {
            "urinishlar": one("SELECT COUNT(*) FROM test_attempts"),
            "topshiriqlar": one("SELECT (SELECT COUNT(*) FROM test_assignments)+(SELECT COUNT(*) FROM lesson_assignments)+(SELECT COUNT(*) FROM material_assignments)"),
            "xatolar/saqlanganlar": one("SELECT (SELECT COUNT(*) FROM student_mistakes)+(SELECT COUNT(*) FROM student_bookmarks)"),
            "faol Battle": one("SELECT COUNT(*) FROM battles WHERE status IN ('lobby','active')")},
    }


def _backup(conn, stamp: str) -> list[str]:
    out = []
    for schema in ("main", "content"):
        path = next(r[2] for r in conn.execute("PRAGMA database_list") if r[1] == schema)
        bk = f"{path}.before-prava-{stamp}.bak"
        src = sqlite3.connect(path); dst = sqlite3.connect(bk)
        src.backup(dst); src.close(); dst.close()
        out.append(bk)
    return out


def _save_media(conn, media_dir: str, actor_id: int, filename: str, data: bytes, alt: str) -> int:
    """media.save'ning tranzaksiyasiz varianti (umumiy tranzaksiya ichida ishlatiladi)."""
    kind, mime, ext = media_svc.classify(data, len(data))
    digest = hashlib.sha256(data).hexdigest()
    rel = f"{digest[:2]}/{digest}.{ext}"
    row = conn.execute("SELECT id FROM media_assets WHERE checksum=?", (digest,)).fetchone()
    if row:
        return row[0]
    full = os.path.join(media_dir, rel)
    if not os.path.exists(full):
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full + ".part", "wb") as f:
            f.write(data)
        os.replace(full + ".part", full)
    cur = conn.execute("INSERT INTO media_assets(filename,kind,mime,size_bytes,checksum,path,alt_text,source,license,uploaded_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (filename, kind, mime, len(data), digest, rel, alt, "Prava-Tezkor", None, actor_id, utcnow()))
    return cur.lastrowid


def _wipe(conn, force: bool) -> None:
    """Eski kontentni o'chiradi. Avatar/popup/e'lon/Yordam rasmlari saqlanadi."""
    keep = {r[0] for r in conn.execute("SELECT avatar_media_id FROM users WHERE avatar_media_id IS NOT NULL")}
    keep |= {r[0] for r in conn.execute("SELECT media_id FROM popups WHERE media_id IS NOT NULL")}
    keep |= {r[0] for r in conn.execute("SELECT media_id FROM media_links WHERE owner_type IN ('announcement')")}
    for t in ("ticket_questions", "ticket_sets", "test_questions", "test_collections", "road_sign_questions", "road_signs", "questions", "question_categories",
              "lessons", "materials"):
        conn.execute(f"DELETE FROM {t}")
    conn.execute("DELETE FROM media_links WHERE owner_type IN ('lesson','material')")
    conn.execute("UPDATE exam_profiles SET selection_rules='{}'")          # eski toifa identifikatorlariga bog'langan edi
    for (mid,) in conn.execute("SELECT id FROM media_assets").fetchall():
        if mid not in keep and not conn.execute("SELECT 1 FROM media_links WHERE media_id=?", (mid,)).fetchone():
            conn.execute("DELETE FROM media_assets WHERE id=?", (mid,))
    for t in ("test_assignments", "lesson_assignments", "lesson_progress", "material_assignments", "student_mistakes", "student_bookmarks",
              "question_attempt_stats", "question_reports", "sign_cards"):
        conn.execute(f"DELETE FROM {t}")
    conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('questions','question_categories','ticket_sets','road_signs','test_collections','lessons','materials')")


def _null_dangling(conn) -> None:
    """Saqlanib qolgan jadvallarda o'chirilgan qatorlarga ishora qiluvchi NULL bo'la oladigan ustunlarni tozalaydi
    (masalan, urinish/jang -> test). NOT NULL ustunlar (urinishdagi savol identifikatori) tarix sifatida qoladi."""
    for db in ("main", "content"):
        for (t,) in conn.execute(f"SELECT name FROM {db}.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            cols = {r[1]: r[3] for r in conn.execute(f"PRAGMA {db}.table_info({t})")}
            for fk in conn.execute(f"PRAGMA {db}.foreign_key_list({t})").fetchall():
                parent, col, pcol = fk[2], fk[3], fk[4] or "id"
                if col in cols and not cols[col] and parent in _PARENTS:
                    conn.execute(f"UPDATE {db}.{t} SET {col}=NULL WHERE {col} IS NOT NULL AND {col} NOT IN (SELECT {pcol} FROM {parent})")


_PARENTS = {"questions", "lessons", "materials", "test_collections", "ticket_sets", "road_signs", "question_categories", "media_assets"}


def run_import(conn, cfg, zip_path: str, *, apply: bool = False, force: bool = False, attach_candidates: bool = False, log=print) -> dict:
    z, names, man, qd, sd = _read_pack(zip_path)
    errs = _check_pack(names, qd, sd)
    if errs:
        _fail("Paketda xatolar bor (hech narsa o'zgarmadi):\n  " + "\n  ".join(errs[:30]) + (f"\n  … yana {len(errs) - 30} ta" if len(errs) > 30 else ""))
    plan = _plan(conn, qd, sd, man)
    if not apply:
        return {"applied": False, "plan": plan}
    dep = plan["akkaunt bazasidagi bog'liq ma'lumot"]
    if plan["akkaunt bazasidagi bog'liq ma'lumot"]["faol Battle"]:
        _fail("Faol Battle bor — avval ular tugashini kuting.")
    if (dep["urinishlar"] or dep["topshiriqlar"] or dep["xatolar/saqlanganlar"]) and not force:
        _fail("Akkaunt bazasida urinishlar/topshiriqlar/xatolar bor. Eski savollar o'chgach, ularning 'xatolarim', 'saqlanganlar' va topshiriqlari tozalanadi "
              "(urinishlar tarixi saqlanadi). Davom etish uchun --force qo'shing.")
    actor = conn.execute("SELECT id FROM users WHERE role IN ('founder','developer') AND status='active' ORDER BY (role='founder') DESC, id LIMIT 1").fetchone()
    need(actor, 409, "no_author", "Avval Boshqaruvchi yoki Dasturchi akkauntini yarating.")
    actor_id = actor[0]
    stamp = utcnow()[:19].replace(":", "").replace("-", "")
    backups = _backup(conn, stamp)
    log("Zaxira: " + ", ".join(backups))
    now = utcnow()
    stats = {"questions": 0, "default_image": 0, "own_image": 0, "tickets": 0, "signs": 0}
    # Eski bazalarda akkaunt jadvallari (urinishlar tarixi, janglar…) kontent jadvallariga FK bilan bog'langan bo'lishi mumkin.
    # Tarix saqlanishi kerak, shuning uchun FK tekshiruvi faqat shu tranzaksiya vaqtida o'chiriladi (tranzaksiyadan oldin o'rnatiladi).
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
      with tx(conn):
          _wipe(conn, force)
          default_id = _save_media(conn, cfg.media_dir, actor_id, "default.jpg", z.read("images/default.jpg"), "Rasm mavjud emas")
          img_cache: dict[str, int] = {}

          def image_id(fn: str) -> int:
              if fn not in img_cache:
                  img_cache[fn] = _save_media(conn, cfg.media_dir, actor_id, fn, z.read("images/" + fn), "Savol rasmi")
              return img_cache[fn]

          cat_ids = {}
          for t in sorted(qd["topics"], key=lambda t: t["order"]):
              cat_ids[t["key"]] = conn.execute("INSERT INTO question_categories(name) VALUES (?)", (t["name"]["lotin"],)).lastrowid
          by_ticket: dict[int, list] = {}
          for q in sorted(qd["questions"], key=lambda q: q["id"]):
              fn = q.get("image") or (q.get("image_candidate") if attach_candidates else None)
              mid = image_id(fn) if fn else default_id
              stats["own_image" if fn else "default_image"] += 1
              letters = [chr(65 + i) for i in range(len(q["options"]))]
              content = {"text": q["text"]["lotin"], "options": [{"key": k, "text": o["lotin"]} for k, o in zip(letters, q["options"])], "correct": [letters[q["correct"] - 1]],
                         "explanation": q["explanation"]["lotin"], "media": {"id": mid}, "reference": f"{q['ticket']}-bilet, {q['number']}-savol",
                         "i18n": {lang: {"text": q["text"][lang], "options": [o[lang] for o in q["options"]], "explanation": q["explanation"][lang]} for lang in i18n_svc.LANGS}}
              clean = validate_question(content, conn)
              search = normalize_uz(" ".join([q["text"]["lotin"], q["text"]["krill"], q["text"]["rus"]]))
              cur = conn.execute("INSERT INTO questions(category_id,content,search_text,difficulty,status,created_by,created_at,updated_at,reviewed_at,reviewer_id,source_ref,needs_image) "
                                 "VALUES (?,?,?,?,?,?,?,?,?,?,?,0)",
                                 (cat_ids[q["topic"]], json.dumps(clean, ensure_ascii=False), search, 2, "published", actor_id, now, now, now, actor_id, f"{SOURCE_PREFIX}{q['id']}"))
              by_ticket.setdefault(q["ticket"], []).append((q["number"], cur.lastrowid))
              stats["questions"] += 1
          for n in sorted(by_ticket):
              cur = conn.execute("INSERT INTO ticket_sets(title,category,status,number,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                                 (f"{n}-bilet", TICKET_CATEGORY, "published", n, actor_id, now, now))
              conn.executemany("INSERT INTO ticket_questions(ticket_id,question_id,order_number) VALUES (?,?,?)", [(cur.lastrowid, qid, num) for num, qid in sorted(by_ticket[n])])
              stats["tickets"] += 1
          gname = {c["key"]: c["name"] for c in sd["categories"]}
          order = {c["key"]: c["order"] for c in sd["categories"]}
          for s in sorted(sd["signs"], key=lambda s: (order[s["category"]], [int(x) if x.isdigit() else 0 for x in s["number"].split(".")])):
              g = gname[s["category"]]
              tr = {lang: {"name": s["name"][lang], "meaning": s["meaning"][lang], "group": g[lang]} for lang in ("krill", "rus")}
              conn.execute("INSERT INTO road_signs(group_name,code,name,meaning,usage_note,similar_ids,media_id,status,created_by,created_at,updated_at,i18n) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                           (g["lotin"], s["number"], s["name"]["lotin"], s["meaning"]["lotin"], None, "[]", default_id, "published", actor_id, now, now, json.dumps(tr, ensure_ascii=False)))
              stats["signs"] += 1
          _null_dangling(conn)
    finally:
        conn.execute("PRAGMA foreign_keys=ON")
    final = {k: conn.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0] for k in ("questions", "question_categories", "ticket_sets", "road_signs", "media_assets")}
    return {"applied": True, "stats": stats, "totals": final, "backups": backups, "plan": plan}


def main(argv=None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0].startswith("-"):
        sys.exit(__doc__)
    path = args[0]
    cfg = get_settings()
    conn = connect(cfg.db_path)
    init_db(conn)
    try:
        r = run_import(conn, cfg, path, apply="--yes" in args, force="--force" in args, attach_candidates="--attach-candidates" in args)
    except ImportError_ as e:
        sys.exit(f"XATO: {e}")
    except Exception as e:     # tranzaksiya orqaga qaytgan; zaxira fayllari yuqorida ko'rsatilgan
        sys.exit(f"XATO: {e}\nBazaga o'zgarish kiritilmadi (tranzaksiya bekor qilindi).")
    finally:
        conn.close()
    if not r["applied"]:
        print("QURUQ SINOV — hech narsa o'zgarmadi.\n" + json.dumps(r["plan"], ensure_ascii=False, indent=2))
        print("\nHaqiqiy yuklash uchun --yes qo'shing (akkaunt ma'lumotlari bo'lsa, --force ham).")
    else:
        print("TAYYOR.\n" + json.dumps({"qo'shildi": r["stats"], "bazada": r["totals"], "zaxira": r["backups"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
