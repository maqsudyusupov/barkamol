"""Ikki bazali arxitektura: akkaunt bazasi (main) va kontent bazasi (content)."""
import os
import sqlite3

from app.db import CONTENT_TABLES, connect, init_db
from app.seed import seed
from conftest import PW


def _tables(path):
    c = sqlite3.connect(path)
    try:
        return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    finally:
        c.close()


def test_tables_are_split_between_files(tmp_path):
    path = str(tmp_path / "accounts.db")
    c = connect(path); init_db(c); seed(c, "founder", PW)
    acc, cont = _tables(path), _tables(str(tmp_path / "accounts.content.db"))
    assert cont == set(CONTENT_TABLES)
    assert not (acc & cont)
    assert {"users", "students", "payments", "test_attempts", "usage_daily", "audit_logs"} <= acc
    assert {"questions", "lessons", "materials", "test_collections", "ticket_sets", "road_signs"} <= cont
    # bazalararo JOIN ishlaydi
    assert c.execute("SELECT COUNT(*) FROM test_attempts ta LEFT JOIN questions q ON q.id=ta.id").fetchone()[0] == 0


def test_no_cross_database_foreign_keys(tmp_path):
    path = str(tmp_path / "a.db")
    c = connect(path); init_db(c)
    for t in _tables(path):
        for fk in c.execute(f"PRAGMA main.foreign_key_list({t})"):
            assert fk[2] not in CONTENT_TABLES, (t, fk[2])
    for t in CONTENT_TABLES:
        for fk in c.execute(f"PRAGMA content.foreign_key_list({t})"):
            assert fk[2] in CONTENT_TABLES, (t, fk[2])


def test_content_pack_is_a_standalone_file(w, tmp_path):
    """Kontent bazasi alohida fayl: boshqa maktab akkauntlarisiz shu faylni olib ishlata oladi."""
    w.questions(5)
    c = w.db
    path = c.execute("PRAGMA database_list").fetchall()
    cfile = next(r[2] for r in path if r[1] == "content")
    c.execute("PRAGMA content.wal_checkpoint(TRUNCATE)")
    other = sqlite3.connect(cfile)
    assert other.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 5
    assert "users" not in _tables(cfile)
    other.close()


def test_legacy_single_db_is_split(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("old_db", os.path.join(os.path.dirname(__file__), "legacy_db_2_8.py"))
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    path = str(tmp_path / "legacy.db")
    raw = sqlite3.connect(path, isolation_level=None); raw.row_factory = sqlite3.Row
    old.init_db(raw)
    from app.services import content
    seed(raw, "founder", PW)
    f = raw.execute("SELECT id FROM users WHERE role='founder'").fetchone()[0]
    cat = raw.execute("INSERT INTO question_categories(name) VALUES ('Belgilar')").lastrowid
    qid = content.create_question(raw, f, cat, {"text": "Savol?", "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}], "correct": ["a"]})["id"]
    content.set_question_status(raw, f, "founder", qid, "published")
    raw.execute("INSERT INTO lessons(title,body,created_by,created_at,updated_at) VALUES ('Dars','x',?,'t','t')", (f,))
    raw.close()
    c = connect(path); init_db(c)                       # migratsiya
    assert c.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM lessons").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM users").fetchone()[0] >= 1
    assert "questions" not in _tables(path) and "questions" in _tables(str(tmp_path / "legacy.content.db"))
    assert os.path.exists(path + ".pre-split.bak")
    for t in _tables(path):
        for fk in c.execute(f"PRAGMA main.foreign_key_list({t})"):
            assert fk[2] not in CONTENT_TABLES, (t, fk[2])
    # yangi yozuvlar ishlaydi, ID lar davom etadi
    q2 = content.create_question(c, f, cat, {"text": "Ikkinchi?", "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}], "correct": ["a"]})["id"]
    assert q2 > qid
    c.close(); c2 = connect(path); init_db(c2)          # ikkinchi ishga tushirish: hech narsa o'zgarmaydi
    assert c2.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 2


def test_content_pack_roundtrip(w, tmp_path):
    from app.config import Settings
    from app.services import content_pack
    w.questions(6)
    c = w.db
    c.execute("PRAGMA content.wal_checkpoint(TRUNCATE)")
    dbfile = next(r[2] for r in c.execute("PRAGMA database_list") if r[1] == "main")
    cfg = Settings(db_path=dbfile, media_dir=str(tmp_path / "media"))
    out = str(tmp_path / "pack.zip")
    r = content_pack.export_pack(cfg, out)
    assert r["counts"]["questions"] == 6
    import zipfile
    z = zipfile.ZipFile(out)
    inner = tmp_path / "x.db"; inner.write_bytes(z.read("content.db"))
    cc = sqlite3.connect(inner)
    assert cc.execute("SELECT COUNT(*) FROM questions WHERE created_by IS NOT NULL").fetchone()[0] == 0   # akkaunt izi yo'q
    assert "users" not in {x[0] for x in cc.execute("SELECT name FROM sqlite_master")}
    cc.close()
    # yangi (bo'sh) o'rnatishga yuklash
    new_cfg = Settings(db_path=str(tmp_path / "new" / "accounts.db"), media_dir=str(tmp_path / "new" / "media"))
    content_pack.import_pack(new_cfg, out)
    n = connect(new_cfg.db_path); init_db(n)
    assert n.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 6
    assert n.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
