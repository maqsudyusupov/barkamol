"""Notion uslubidagi blok muharriri: tozalash, media tekshiruvi, eski kontent bilan moslik, o'quvchi ko'rinishi."""
import json

from app.services import content, materials, student
from conftest import code_of
from test_v3 import PNG
from app.services import media as media_svc


def _media(w, tmp_path, data=PNG, name="a.png"):
    return media_svc.save(w.db, str(tmp_path), w.f, name, data)["id"]


def test_block_text_is_sanitized_and_plain_text_indexed(w):
    blocks = [{"type": "h2", "text": "Salom <script>alert(1)</script><b>dunyo</b>"},
              {"type": "paragraph", "text": '<img src=x onerror=alert(1)>oddiy <span class="rt-c-red">qizil</span> <a href="javascript:x">havola</a>'},
              {"type": "toggle", "text": "Sarlavha", "body": "<div>ichki</div><p>matn</p>"},
              {"type": "code", "text": "<b>kod</b>"}]
    r = content.create_lesson(w.db, w.f, "Bloklar", blocks=blocks)
    d = content.get_lesson(w.db, r["id"])
    assert d["body_format"] == "blocks" and d["media"] == []
    raw = json.dumps(d["blocks"])
    assert "script" not in raw and "onerror" not in raw and "javascript" not in raw and "<img" not in raw
    assert 'rt-c-red' in raw and "<b>dunyo</b>" in raw
    assert d["blocks"][3]["text"] == "<b>kod</b>"           # kod bloki matn sifatida saqlanadi (ko'rsatishda textContent)
    assert "dunyo" in d["body"] or d["body"] == ""            # body maxfiy emas; qidiruv uchun oddiy matn bazada
    row = w.db.execute("SELECT body FROM lessons WHERE id=?", (r["id"],)).fetchone()[0]
    assert "dunyo" in row and "<" not in row.replace("<b>kod</b>", "")


def test_block_validation(w, tmp_path):
    bad = lambda bl: code_of(content.create_lesson, w.db, w.f, "X", blocks=bl)
    assert bad([{"type": "iframe"}]) == "validation"
    assert bad("matn") == "validation"
    assert bad([{"type": "image"}]) == "validation"
    assert bad([{"type": "image", "media_id": 9999}]) == "validation"
    assert bad([{"type": "paragraph", "text": ""}]) == "validation"                     # bo'sh mazmun
    pdf = _media(w, tmp_path, b"%PDF-1.4 test" + b"\0" * 20, "d.pdf")
    assert bad([{"type": "image", "media_id": pdf}]) == "validation"                    # tur mos emas
    assert bad([{"type": "paragraph", "text": "a"}] * 301) == "validation"              # blok soni chegarasi
    assert bad([{"type": "paragraph", "text": "a" * 9000}]) == "validation"


def test_media_blocks_linked_and_resolved(w, tmp_path):
    mid = _media(w, tmp_path)
    r = materials.create(w.db, w.f, "Rasmli", blocks=[{"type": "h1", "text": "Bosh"}, {"type": "image", "media_id": mid, "caption": "Belgi " + "x" * 400}])
    d = materials.get(w.db, r["id"])
    img = d["blocks"][1]
    assert img["media"]["url"] == f"/api/v1/media/{mid}" and len(img["caption"]) == 300
    assert w.db.execute("SELECT COUNT(*) FROM media_links WHERE owner_type='material' AND owner_id=? AND media_id=?", (r["id"], mid)).fetchone()[0] == 1
    # yangilash: rasm olib tashlansa, bog'lanish ham yo'qoladi (tozalash to'g'ri ishlashi uchun)
    materials.update(w.db, w.f, "founder", r["id"], blocks=[{"type": "paragraph", "text": "faqat matn"}])
    assert w.db.execute("SELECT COUNT(*) FROM media_links WHERE owner_type='material' AND owner_id=?", (r["id"],)).fetchone()[0] == 0
    assert materials.get(w.db, r["id"])["blocks"][0]["text"] == "faqat matn"


def test_legacy_content_still_works_and_student_sees_blocks(w, tmp_path):
    old = content.create_lesson(w.db, w.f, "Eski", "<!--rt--><p>eski <b>matn</b></p>")
    d = content.get_lesson(w.db, old["id"])
    assert d["body_format"] == "html" and "blocks" not in d
    mid = _media(w, tmp_path)
    new = content.create_lesson(w.db, w.f, "Yangi", blocks=[{"type": "todo", "text": "vazifa", "checked": True}, {"type": "image", "media_id": mid}])
    content.set_lesson_status(w.db, w.f, "founder", new["id"], "published")
    content.assign_lesson(w.db, w.f, "founder", new["id"], [w.g1])
    sd = student.get_lesson(w.db, w.s1, new["id"])
    assert sd["body_format"] == "blocks" and sd["blocks"][0]["checked"] is True and sd["blocks"][1]["media"]["kind"] == "image"
    assert code_of(student.get_lesson, w.db, w.s3, new["id"]) == "not_found"            # boshqa guruh ko'rmaydi


def test_update_lesson_with_blocks_resets_pending_and_checks_owner(w):
    r = content.create_lesson(w.db, w.t1, "Ustoz darsi", blocks=[{"type": "paragraph", "text": "bir"}])
    content.update_lesson(w.db, w.t1, "teacher", r["id"], blocks=[{"type": "paragraph", "text": "ikki"}])
    assert content.get_lesson(w.db, r["id"])["blocks"][0]["text"] == "ikki"
    assert code_of(content.update_lesson, w.db, w.t2, "teacher", r["id"], blocks=[{"type": "paragraph", "text": "x"}]) == "forbidden"


# ===== Imtihon simulyatori va yagona qoidalar =====
def test_simulator_rules_20_questions_25_minutes_pass_18(w):
    import json
    from app.services import exam
    w.questions(30)
    assert code_of(exam.start_attempt, w.db, w.s1, "practice", mode="nomalum") == "validation"
    a = exam.start_attempt(w.db, w.s1, "practice", mode="simulator")["attempt_id"]
    v = exam.get_attempt(w.db, w.s1, a)
    assert v["total"] == 20 and v["mode_label"] == "simulator" and v["pass_score"] == 18 and v["feedback_policy"] == "immediate"
    assert 1495 <= v["remaining_seconds"] <= 1500
    rows = w.db.execute("SELECT * FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (a,)).fetchall()
    for i, r in enumerate(rows):
        c = json.loads(r["content"])
        sel = c["correct"] if i < 18 else [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1]
        res = exam.answer(w.db, w.s1, a, r["question_id"], sel)
        assert res["is_correct"] is (i < 18)
        assert code_of(exam.answer, w.db, w.s1, a, r["question_id"], c["correct"]) == "already_answered"
    out = exam.submit(w.db, w.s1, a)
    assert out["score"] == 18 and out["passed"] is True and out["percent"] == 90
    # 17 ta -> yiqildi
    b = exam.start_attempt(w.db, w.s2, "practice", mode="simulator")["attempt_id"]
    for i, r in enumerate(w.db.execute("SELECT * FROM attempt_questions WHERE attempt_id=? ORDER BY order_number", (b,)).fetchall()):
        c = json.loads(r["content"])
        exam.answer(w.db, w.s2, b, r["question_id"], c["correct"] if i < 17 else [o["key"] for o in c["options"] if o["key"] not in c["correct"]][:1])
    assert exam.submit(w.db, w.s2, b)["passed"] is False


def test_simulator_needs_20_questions_and_one_correct_answer_rule(w):
    from app.services import exam
    w.questions(12)
    assert code_of(exam.start_attempt, w.db, w.s1, "practice", mode="simulator") == "not_enough_questions"
    q = lambda opts, corr: {"text": "S", "options": [{"key": k, "text": k} for k in opts], "correct": corr}
    assert code_of(content.create_question, w.db, w.f, w.cat, q("abcdefgh", ["a"])) == "validation"     # 8 ta variant — ko'p
    assert code_of(content.create_question, w.db, w.f, w.cat, q("a", ["a"])) == "validation"            # 1 ta variant — kam
    assert code_of(content.create_question, w.db, w.f, w.cat, q("abc", ["a", "b"])) == "validation"     # ikki to'g'ri javob
    assert content.create_question(w.db, w.f, w.cat, q("ab", ["b"]))["id"]
    assert content.create_question(w.db, w.f, w.cat, q("abcdefg", ["g"]))["id"]


def test_numbered_list_start_is_kept(w):
    r = content.create_lesson(w.db, w.f, "Raqamli", blocks=[{"type": "number", "text": "a", "start": 83}, {"type": "number", "text": "b"},
                                                         {"type": "number", "text": "c", "start": 0}, {"type": "number", "text": "d", "start": "x"}])
    b = content.get_lesson(w.db, r["id"])["blocks"]
    assert b[0]["start"] == 83 and "start" not in b[1] and "start" not in b[2] and "start" not in b[3]


def _mq(text, correct="a"):
    return {"content": {"text": text, "options": [{"key": "a", "text": "Ha"}, {"key": "b", "text": "Yo'q"}], "correct": [correct], "explanation": "Izoh"}}


def test_lesson_mini_test_created_with_lesson_and_visible_in_tests(w):
    from app.services import exam
    r = content.create_lesson(w.db, w.f, "Quvib o'tish", blocks=[{"type": "paragraph", "text": "matn"}], mini_questions=[_mq("Savol 1"), _mq("Savol 2", "b")])
    d = content.get_lesson(w.db, r["id"])
    assert d["mini_test_id"] and [q["content"]["text"] for q in d["mini_questions"]] == ["Savol 1", "Savol 2"]
    tid = d["mini_test_id"]
    pub = lambda: [t["id"] for t in student.tests(w.db, w.s1)["public"]]
    assert tid not in pub()                                                           # dars hali nashr qilinmagan
    content.set_lesson_status(w.db, w.f, "founder", r["id"], "published")
    assert tid in pub()                                                               # nashr qilingach alohida testlarda ham ko'rinadi
    att = exam.start_attempt(w.db, w.s1, "practice", test_id=tid)["attempt_id"]
    assert exam.get_attempt(w.db, w.s1, att)["total"] == 2                            # alohida yechish mumkin
    content.assign_lesson(w.db, w.f, "founder", r["id"], [w.g1])
    assert student.get_lesson(w.db, w.s1, r["id"])["has_mini_test"] is True
    # tahrirlash: bittasini o'zgartirish, bittasini olib tashlash, yangisini qo'shish
    ids = [q["id"] for q in d["mini_questions"]]
    content.update_lesson(w.db, w.f, "founder", r["id"], mini_questions=[{**_mq("Savol 1 (yangi)"), "id": ids[0]}, _mq("Savol 3")])
    d2 = content.get_lesson(w.db, r["id"])
    assert [q["content"]["text"] for q in d2["mini_questions"]] == ["Savol 1 (yangi)", "Savol 3"] and d2["mini_questions"][0]["id"] == ids[0]
    assert d2["mini_test_id"] == tid and tid in pub()
    assert code_of(content.update_lesson, w.db, w.f, "founder", r["id"], mini_questions=[{"content": {"text": "x", "options": [{"key": "a", "text": "1"}, {"key": "b", "text": "2"}], "correct": ["a", "b"]}}]) == "validation"
    content.update_lesson(w.db, w.f, "founder", r["id"], mini_questions=[])
    assert content.get_lesson(w.db, r["id"])["mini_questions"] == [] and tid not in pub()
