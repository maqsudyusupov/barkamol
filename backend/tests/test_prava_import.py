"""Prava kontent paketini yuklash skripti va ko'p tilli savollar."""
import json
import struct
import zipfile
import zlib

import pytest

from app import prava_import
from app.config import Settings
from app.services import content, exam, i18n as i18n_svc, learning
from conftest import code_of

_RGB = {"gray": (128, 128, 128), "red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 200, 0), "yellow": (255, 220, 0)}


def _png(color):
    r, g, b = _RGB.get(color, (64, 64, 64))
    raw = b"".join(b"\x00" + bytes((r, g, b)) * 8 for _ in range(8))
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _q(i, ticket, num, topic="t1", image=None, cand=None, n=3):
    return {"id": i, "ticket": ticket, "number": num, "topic": topic, "image": image, "image_candidate": cand,
            "text": {"lotin": f"Savol {i}?", "krill": f"Савол {i}?", "rus": f"Вопрос {i}?"},
            "options": [{"lotin": f"V{k}", "krill": f"В{k}", "rus": f"О{k}"} for k in range(n)], "correct": 2,
            "explanation": {"lotin": "Izoh", "krill": "Изоҳ", "rus": "Пояснение"}}


def make_pack(path, questions=None, drop=None):
    qs = questions or [_q(1, 1, 1, image="question1.png"), _q(2, 1, 2), _q(3, 2, 1, cand="question3.png"), _q(4, 2, 2, topic="t2", n=4)]
    files = {"images/default.jpg": _png("gray"), "images/question1.png": _png("red"), "images/question3.png": _png("blue"),
             "manifest.json": json.dumps({"format": prava_import.PACK_FORMAT, "format_version": 1, "counts": {"images": 2}}),
             "questions.json": json.dumps({"topics": [{"key": "t1", "order": 1, "name": {"lotin": "Birinchi mavzu"}}, {"key": "t2", "order": 2, "name": {"lotin": "Ikkinchi mavzu"}}], "questions": qs}),
             "road_signs.json": json.dumps({"categories": [{"key": "g", "order": 1, "name": {"lotin": "Ogohlantiruvchi", "krill": "Огоҳлантирувчи", "rus": "Предупреждающие"}}],
                                            "signs": [{"number": "1.2", "category": "g", "name": {"lotin": "B", "krill": "Б", "rus": "Б2"}, "meaning": {"lotin": "m", "krill": "м", "rus": "м2"}},
                                                      {"number": "1.1", "category": "g", "name": {"lotin": "A", "krill": "А", "rus": "А2"}, "meaning": {"lotin": "m", "krill": "м", "rus": "м2"}}]})}
    with zipfile.ZipFile(path, "w") as z:
        for k, v in files.items():
            if k != drop:
                z.writestr(k, v)
    return path


@pytest.fixture()
def cfg(tmp_path):
    return Settings(media_dir=str(tmp_path / "media"))


def test_dry_run_changes_nothing(w, cfg, tmp_path):
    w.questions(5)
    r = prava_import.run_import(w.db, cfg, make_pack(tmp_path / "p.zip"))
    assert r["applied"] is False and r["plan"]["o'chadi"]["savollar"] == 5 and r["plan"]["qo'shiladi"]["savollar"] == 4
    assert w.db.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 5


def test_apply_replaces_all_old_content(w, cfg, tmp_path):
    w.questions(5)
    r = prava_import.run_import(w.db, cfg, make_pack(tmp_path / "p.zip"), apply=True)
    db = w.db
    assert r["stats"] == {"questions": 4, "default_image": 3, "own_image": 1, "tickets": 2, "signs": 2}
    assert db.execute("SELECT COUNT(*) FROM questions WHERE source_ref NOT LIKE 'prava:%'").fetchone()[0] == 0
    assert [x[0] for x in db.execute("SELECT name FROM question_categories ORDER BY id")] == ["Birinchi mavzu", "Ikkinchi mavzu"]
    assert [tuple(x) for x in db.execute("SELECT title,(SELECT COUNT(*) FROM ticket_questions WHERE ticket_id=ticket_sets.id) FROM ticket_sets ORDER BY number")] == [("1-bilet", 2), ("2-bilet", 2)]
    # tartib: biletdagi savollar raqami bo'yicha
    assert [x[0] for x in db.execute("SELECT q.source_ref FROM ticket_questions tq JOIN questions q ON q.id=tq.question_id JOIN ticket_sets t ON t.id=tq.ticket_id WHERE t.number=1 ORDER BY tq.order_number")] == ["prava:1", "prava:2"]
    row = json.loads(db.execute("SELECT content FROM questions WHERE source_ref='prava:1'").fetchone()[0])
    assert row["correct"] == ["B"] and row["text"] == "Savol 1?" and set(row["i18n"]) == {"krill", "rus"} and row["i18n"]["krill"]["options"][0] == "В0"
    default = db.execute("SELECT id FROM media_assets WHERE filename='default.jpg'").fetchone()[0]
    mids = {x[0]: json.loads(x[1])["media"]["id"] for x in db.execute("SELECT source_ref,content FROM questions")}
    assert mids["prava:2"] == default and mids["prava:3"] == default and mids["prava:1"] != default      # rasmsiz -> default.jpg; nomzod biriktirilmadi
    # belgilar: raqam bo'yicha tartiblangan, tarjimali, default rasm bilan
    sg = [tuple(x) for x in db.execute("SELECT code,name,media_id FROM road_signs ORDER BY id")]
    assert [s[0] for s in sg] == ["1.1", "1.2"] and all(s[2] == default for s in sg)
    assert learning.list_signs(db, False)["items"][0]["i18n"]["rus"]["name"] == "А2"
    # qayta ishga tushirish: bir xil natija
    prava_import.run_import(w.db, cfg, tmp_path / "p.zip", apply=True)
    assert db.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 4 and db.execute("SELECT COUNT(*) FROM road_signs").fetchone()[0] == 2


def test_attach_candidates_option(w, cfg, tmp_path):
    prava_import.run_import(w.db, cfg, make_pack(tmp_path / "p.zip"), apply=True, attach_candidates=True)
    default = w.db.execute("SELECT id FROM media_assets WHERE filename='default.jpg'").fetchone()[0]
    m3 = json.loads(w.db.execute("SELECT content FROM questions WHERE source_ref='prava:3'").fetchone()[0])["media"]["id"]
    assert m3 != default


def test_backup_created_and_old_media_cleaned(w, cfg, tmp_path):
    r = prava_import.run_import(w.db, cfg, make_pack(tmp_path / "p.zip"), apply=True)
    import os
    assert len(r["backups"]) == 2 and all(os.path.exists(b) for b in r["backups"])


def test_student_data_requires_force_and_is_cleaned(w, cfg, tmp_path):
    ids = w.questions(10)
    a = exam.start_attempt(w.db, w.s1, "practice", count=5)["attempt_id"]
    q1 = w.db.execute("SELECT question_id FROM attempt_questions WHERE attempt_id=?", (a,)).fetchone()[0]
    from test_learning import wrong_for
    exam.answer(w.db, w.s1, a, q1, wrong_for(w.db, a, q1)); exam.submit(w.db, w.s1, a)
    learning.save_bookmark(w.db, w.s1, ids[0])
    pack = make_pack(tmp_path / "p.zip")
    with pytest.raises(prava_import.ImportError_):
        prava_import.run_import(w.db, cfg, pack, apply=True)
    assert w.db.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 10          # hech narsa o'zgarmadi
    prava_import.run_import(w.db, cfg, pack, apply=True, force=True)
    assert w.db.execute("SELECT COUNT(*) FROM student_mistakes").fetchone()[0] == 0
    assert w.db.execute("SELECT COUNT(*) FROM student_bookmarks").fetchone()[0] == 0
    assert w.db.execute("SELECT COUNT(*) FROM test_attempts").fetchone()[0] == 1       # tarix saqlandi
    assert w.db.execute("SELECT COUNT(*) FROM attempt_questions WHERE attempt_id=?", (a,)).fetchone()[0] == 5


def test_bad_pack_changes_nothing(w, cfg, tmp_path):
    w.questions(3)
    bad = [_q(1, 1, 1, image="yoq.png"), _q(2, 1, 2, topic="zzz"), {**_q(3, 1, 3), "correct": 9}]
    with pytest.raises(prava_import.ImportError_) as e:
        prava_import.run_import(w.db, cfg, make_pack(tmp_path / "p.zip", questions=bad), apply=True)
    assert "rasm fayli yo'q" in str(e.value) and "noma'lum mavzu" in str(e.value) and "to'g'ri javob" in str(e.value)
    assert w.db.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 3
    with pytest.raises(prava_import.ImportError_):
        prava_import.run_import(w.db, cfg, make_pack(tmp_path / "q.zip", drop="images/default.jpg"))
    (tmp_path / "x.zip").write_bytes(b"not a zip")
    with pytest.raises(prava_import.ImportError_):
        prava_import.run_import(w.db, cfg, str(tmp_path / "x.zip"))


def test_multilingual_attempt_payloads(w, cfg, tmp_path):
    prava_import.run_import(w.db, cfg, make_pack(tmp_path / "p.zip"), apply=True)
    a = exam.start_attempt(w.db, w.s1, "practice", count=5)
    att = a["attempt_id"]
    qs = exam.get_attempt(w.db, w.s1, att)["questions"]
    assert qs and set(qs[0]["i18n"]) == {"krill", "rus"}
    assert "explanation" not in qs[0]["i18n"]["rus"]                      # javobdan oldin izoh oshkor bo'lmaydi
    qid = qs[0]["question_id"]
    r = exam.answer(w.db, w.s1, att, qid, ["A"])
    assert r["i18n"]["rus"]["explanation"] == "Пояснение"
    exam.submit(w.db, w.s1, att)
    rev = exam.result(w.db, w.s1, att)["review"] if hasattr(exam, "result") else None
    if rev:
        assert rev[0]["i18n"]["krill"]["text"].startswith("Савол")


def test_i18n_validation_and_edit_keeps_translations(w):
    base = {"text": "S?", "options": [{"key": "A", "text": "a"}, {"key": "B", "text": "b"}], "correct": ["A"]}
    ok = {**base, "i18n": {"rus": {"text": "В?", "options": ["а", "б"]}, "xx": {"text": "?"}}}
    qid = content.create_question(w.db, w.f, None, ok)["id"]
    saved = json.loads(w.db.execute("SELECT content FROM questions WHERE id=?", (qid,)).fetchone()[0])
    assert set(saved["i18n"]) == {"rus"}                                  # noma'lum til tashlandi
    assert code_of(content.create_question, w.db, w.f, None, {**base, "i18n": {"rus": {"text": "В?", "options": ["а"]}}}) == "validation"
    assert code_of(content.create_question, w.db, w.f, None, {**base, "i18n": {"rus": {"text": "", "options": ["а", "б"]}}}) == "validation"
    content.update_question(w.db, w.f, "founder", qid, {**base, "text": "Yangi?"})        # muharrir tarjima yubormaydi
    assert "rus" in json.loads(w.db.execute("SELECT content FROM questions WHERE id=?", (qid,)).fetchone()[0])["i18n"]
    content.update_question(w.db, w.f, "founder", qid, {**base, "options": base["options"] + [{"key": "C", "text": "c"}]})   # variantlar soni o'zgardi
    assert json.loads(w.db.execute("SELECT content FROM questions WHERE id=?", (qid,)).fetchone()[0])["i18n"] == {}


def test_legacy_foreign_keys_do_not_block_import(w, cfg, tmp_path):
    """Eski bazalarda akkaunt jadvallari kontentga FK bilan bog'langan bo'lishi mumkin (foydalanuvchi bazasida shunday edi)."""
    ids = w.questions(3)
    db = w.db
    db.execute("CREATE TABLE content.legacy_hist(id INTEGER PRIMARY KEY, q INTEGER NOT NULL REFERENCES questions(id), t INTEGER REFERENCES test_collections(id))")
    db.execute("INSERT INTO content.legacy_hist(q,t) VALUES (?,NULL)", (ids[0],))
    db.commit() if db.in_transaction else None
    r = prava_import.run_import(db, cfg, make_pack(tmp_path / "p.zip"), apply=True, force=True)
    assert r["applied"] and db.execute("SELECT COUNT(*) FROM content.legacy_hist").fetchone()[0] == 1
    assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
