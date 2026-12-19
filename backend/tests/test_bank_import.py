"""2026 yil biletlarini import qilish: tartib/raqam, buzilgan savollar, idempotentlik, rasm biriktirish."""
from app import bank_import
from app.services import exam, learning, student
from conftest import code_of
from test_v3 import PNG
from app.services import media as media_svc

SAMPLE = """Avto test savollari va javoblari
2 ta savol, 2 ta bilet
manba
18.10.2026
complexprogrammer.uz/avtotest · 1

1-bilet
1. Quyidagi belgining ta’sir oralig‘ida to‘xtashga ruxsat beriladimi?
A) Ha.
✔ B) Yo‘q.
2. Haydovchi harakatlanishni boshlashdan oldin
nima qilishi kerak?
A) Tekshirishi.
✔ B) Ishonch hosil qilishi
kerak.
C) Ishora berishi.
complexprogrammer.uz/avtotest · 2
3. Matn bor lekin javoblar buzilgan
✔ A) bitta variant
4. Ikki to‘g‘ri belgi bor savol matni
✔ A) bir
✔ B) ikki
5. Oddiy savol matni yetarli uzunlikda
✔ A) to‘g‘ri
B) noto‘g‘ri
6. Oltinchi savol matni yetarli uzunlikda
A) bir
✔ B) ikki
7. Yettinchi savol matni yetarli uzunlikda
A) bir
✔ B) ikki
9. To‘qqizinchi savol matni yetarli uzunlikda
A) bir
✔ B) ikki

2-bilet
1. Birinchi savol matni yetarli uzunlikda
✔ A) a
B) b
"""


def test_parse_order_multiline_and_problems():
    d = bank_import.parse(SAMPLE)
    assert [t["n"] for t in d["tickets"]] == [1, 2]
    qs = {q["n"]: q for q in d["tickets"][0]["questions"]}
    assert sorted(qs) == [1, 2, 5, 6, 7, 9]
    assert qs[2]["text"] == "Haydovchi harakatlanishni boshlashdan oldin nima qilishi kerak?"
    assert qs[2]["options"][1] == ("B", "Ishonch hosil qilishi kerak.") and qs[2]["correct"] == "B"
    assert "ta'sir oralig'ida" in qs[1]["text"]                                  # apostrof variantlari to'g'rilangan
    reasons = {(p["ticket"], p["question"]): p["reason"] for p in d["problems"]}
    assert "1 ta" in reasons[(1, 3)] or "(1)" in reasons[(1, 3)]                  # bitta variant
    assert reasons[(1, 4)].startswith("to'g'ri javob belgisi 2")                  # ikki to'g'ri
    assert reasons[(1, 8)] == "manba faylda yo'q" and reasons[(1, 10)] == "manba faylda yo'q"


def test_import_idempotent_numbers_and_image_flags(w):
    rep = bank_import.run_import(w.db, w.f, SAMPLE)
    assert rep["tickets_added"] == 2 and rep["questions_added"] == 7
    again = bank_import.run_import(w.db, w.f, SAMPLE)
    assert again["tickets_added"] == 0 and again["questions_added"] == 0
    rows = student.list_tickets if False else learning.list_tickets_student(w.db, w.s1)
    t = [x for x in rows if x["title"] in ("1-bilet", "2-bilet")]
    assert [x["title"] for x in t] == ["1-bilet", "2-bilet"] and t[0]["question_count"] == 6
    ref = lambda r: w.db.execute("SELECT id, needs_image FROM questions WHERE source_ref=?", (r,)).fetchone()
    assert ref("2026:1:1")["needs_image"] == 1 and ref("2026:1:5")["needs_image"] == 0          # «Quyidagi belgining…» rasm kerak
    # rasmga tayanadigan savol tasodifiy tanlovga tushmaydi, lekin biletda bor
    assert ref("2026:1:1")["id"] not in exam._pick(w.db, 50)
    a = exam.start_attempt(w.db, w.s1, "practice", ticket_id=[x["id"] for x in t][0])["attempt_id"]
    v = exam.get_attempt(w.db, w.s1, a)
    assert [q["number"] for q in v["questions"]] == [1, 2, 3, 4, 5, 6] and v["questions"][0]["needs_image"] is True
    # rasm biriktirish
    mid = media_svc.save(w.db, __import__("tempfile").mkdtemp(), w.f, "x.png", PNG)["id"]
    bank_import.attach_image(w.db, 1, 1, mid)
    assert ref("2026:1:1")["needs_image"] == 0 and ref("2026:1:1")["id"] in exam._pick(w.db, 50)
    assert code_of(bank_import.attach_image, w.db, 99, 1, mid) == "not_found"


def test_real_2026_file_loads_completely():
    text = open(bank_import.DEFAULT_FILE, encoding="utf-8").read()
    d = bank_import.parse(text)
    assert [t["n"] for t in d["tickets"]] == list(range(1, 140))
    n = sum(len(t["questions"]) for t in d["tickets"])
    assert n >= 1340 and n + len(d["problems"]) >= 1383 - 5
    for t in d["tickets"]:
        nums = [q["n"] for q in t["questions"]]
        assert nums == sorted(set(nums))
        for q in t["questions"]:
            assert 2 <= len(q["options"]) <= 7 and q["correct"] in {k for k, _ in q["options"]}
