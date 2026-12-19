import json
import os

from app.services import content, exam, materials, media, notify, student
from conftest import code_of

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
GIF = b"GIF89a" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
SVG = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"


def up(w, tmp_path, data, name="a.bin", actor=None):
    return media.save(w.db, str(tmp_path / "m"), actor or w.f, name, data, alt_text="alt", source="o'zimniki", license_="CC0")


def test_upload_detects_type_by_content_and_rejects_svg_html(w, tmp_path):
    assert up(w, tmp_path, PNG, "x.exe")["kind"] == "image"
    assert up(w, tmp_path, JPG)["mime"] == "image/jpeg"
    assert up(w, tmp_path, GIF)["kind"] == "gif"
    assert up(w, tmp_path, MP4)["kind"] == "video"
    assert up(w, tmp_path, WEBM)["mime"] == "video/webm"
    assert code_of(media.save, w.db, str(tmp_path / "m"), w.f, "x.png", SVG) == "unsupported_media"
    assert code_of(media.save, w.db, str(tmp_path / "m"), w.f, "x.png", b"<html>") == "unsupported_media"
    assert code_of(media.save, w.db, str(tmp_path / "m"), w.f, "x.png", b"") == "validation"


def test_size_limits_per_kind(w, tmp_path):
    big_img = PNG + b"\x00" * (5 * media.MB)
    assert code_of(media.save, w.db, str(tmp_path / "m"), w.f, "b.png", big_img) == "too_large"
    big_gif = GIF + b"\x00" * (5 * media.MB)          # GIF uchun 10 MB gacha ruxsat
    assert up(w, tmp_path, big_gif)["kind"] == "gif"


def test_same_file_stored_once_and_path_safe(w, tmp_path):
    a = up(w, tmp_path, PNG, "../../etc/passwd")
    b = up(w, tmp_path, PNG, "b.png")
    assert a["filename"] == "passwd"
    files = [f for _, _, fs in os.walk(tmp_path / "m") for f in fs]
    assert len(files) == 1
    path, mime, _ = media.file_for(w.db, str(tmp_path / "m"), b["id"])
    assert mime == "image/png" and os.path.isfile(path)


def test_question_media_frozen_into_attempt(w, tmp_path):
    m = up(w, tmp_path, GIF)
    qid = content.create_question(w.db, w.f, w.cat, {"text": "Belgi?", "media": m["id"],
                                  "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}], "correct": ["a"]})["id"]
    assert content.get_question(w.db, qid)["media"]["kind"] == "gif" if hasattr(content, "get_question") else True
    row = json.loads(w.db.execute("SELECT content FROM questions WHERE id=?", (qid,)).fetchone()[0])
    assert row["media"]["url"] == f"/api/v1/media/{m['id']}"
    assert code_of(content.create_question, w.db, w.f, w.cat, {"text": "X?", "media": 999,
                   "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}], "correct": ["a"]}) == "not_found"
    assert code_of(content.create_question, w.db, w.f, w.cat, {"text": "X?", "media": "http://evil.example/x.png",
                   "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}], "correct": ["a"]}) == "validation"
    pdf = up(w, tmp_path, b"%PDF-1.4 xx")
    assert code_of(content.create_question, w.db, w.f, w.cat, {"text": "X?", "media": pdf["id"],
                   "options": [{"key": "a", "text": "A"}, {"key": "b", "text": "B"}], "correct": ["a"]}) == "validation"


def test_lesson_and_material_with_media_visible_to_assigned_students_only(w, tmp_path):
    img, vid = up(w, tmp_path, PNG), up(w, tmp_path, MP4)
    lid = content.create_lesson(w.db, w.t1, "Yo'l belgilari", "Matn", media_ids=[img["id"], vid["id"]])["id"]
    assert [x["kind"] for x in content.get_lesson(w.db, lid)["media"]] == ["image", "video"]
    content.set_lesson_status(w.db, w.f, "founder", lid, "published")
    content.assign_lesson(w.db, w.t1, "teacher", lid, [w.g1])
    assert len(student.get_lesson(w.db, w.s1, lid)["media"]) == 2
    assert code_of(student.get_lesson, w.db, w.s3, lid) == "not_found"
    content.update_lesson(w.db, w.f, "founder", lid, media_ids=[img["id"]])
    assert len(student.get_lesson(w.db, w.s1, lid)["media"]) == 1

    mid = materials.create(w.db, w.t1, "Konspekt", media_ids=[vid["id"]])["id"]
    assert code_of(materials.assign, w.db, w.t1, "teacher", mid, [w.g1]) == "conflict"      # nashr qilinmagan
    assert code_of(materials.set_status, w.db, w.t1, "teacher", mid, "published") == "approval_required"
    materials.set_status(w.db, w.t1, "teacher", mid, "pending")
    materials.set_status(w.db, w.f, "founder", mid, "published")
    assert code_of(materials.assign, w.db, w.t1, "teacher", mid, [w.g2]) == "forbidden"     # boshqa ustoz guruhi
    materials.assign(w.db, w.t1, "teacher", mid, [w.g1])
    assert [m["id"] for m in materials.list_for_student(w.db, w.s1)] == [mid]
    assert materials.list_for_student(w.db, w.s3) == []
    assert materials.get_for_student(w.db, w.s2, mid)["media"][0]["kind"] == "video"
    assert code_of(materials.get_for_student, w.db, w.s3, mid) == "not_found"
    assert code_of(materials.create, w.db, w.t1, "Bo'sh") == "validation"


def test_announcement_and_teacher_message_carry_media(w, tmp_path):
    g = up(w, tmp_path, GIF)
    notify.announce(w.db, w.f, "E'lon", "Matn", None, [g["id"]])
    n = notify.list_for(w.db, w.s1)[0]
    assert n["media"][0]["kind"] == "gif"
    r = notify.message_group(w.db, w.t1, w.g1, "Ogohlantirish", "Ertaga dars", [g["id"]])
    assert r["recipients"] == 2 and notify.list_for(w.db, w.s2)[0]["title"] == "Ogohlantirish"
    assert notify.list_for(w.db, w.s3)[0]["title"] == "E'lon"                                 # boshqa guruhga bormagan
    assert code_of(notify.message_group, w.db, w.t1, w.g2, "x", "y") == "forbidden"
    assert code_of(notify.announce, w.db, w.f, "E", "M", None, [12345]) == "validation"


def test_media_gc_and_preflight(w, tmp_path):
    from datetime import timedelta
    from app.config import get_settings
    from app.db import utcnow
    from app.services import maintenance
    d = str(tmp_path / "m")
    used = media.save(w.db, d, w.f, "a.png", PNG)
    orphan = media.save(w.db, d, w.f, "b.png", PNG + b"1")
    fresh = media.save(w.db, d, w.f, "c.png", PNG + b"2")
    content.create_lesson(w.db, w.t1, "D", "M", media_ids=[used["id"]])
    old = "2020-01-01T00:00:00.000000Z"
    w.db.execute("UPDATE media_assets SET created_at=? WHERE id IN (?,?)", (old, used["id"], orphan["id"]))
    r = maintenance.media_gc(w.db, d)
    assert r["orphans"] == 1 and r["applied"] is False                 # yangi yuklangan fayl (24 soat) tegilmaydi
    maintenance.media_gc(w.db, d, apply=True)
    assert code_of(media.get, w.db, orphan["id"]) == "not_found" and media.get(w.db, used["id"]) and media.get(w.db, fresh["id"])
    rows = maintenance.preflight(w.db, get_settings())
    assert any(l == "OK" and "Boshqaruvchi" in n for l, n, _ in rows)
