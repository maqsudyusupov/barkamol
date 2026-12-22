"""Demo ma'lumotlar — tizimni sinab ko'rish uchun (ixtiyoriy).

DIQQAT: bu savollar HAQIQIY imtihon bazasi EMAS. Ular umumiy xavfsizlik qoidalari bo'yicha qisqa namunalar.
Haqiqiy ishga tushirishdan oldin rasmiy savollar bazasini qonuniy yo'l bilan olib, import qiling.

Ishga tushirish:   python -m app.demo
Akkauntlar:        ustoz1 / ali / vali / sami   — parol: Demo-2026! (birinchi kirishda almashtiriladi)
"""
from .config import Settings, get_settings
from .db import connect, init_db
from .services import content, finance, founder, structure

DEMO_PASSWORD = "Demo-2026!"
CATEGORY = "Demo: umumiy qoidalar"
PROFILE_NAME = "DEMO imtihon (rasmiy emas)"

# (savol, [variantlar], [to'g'ri variant indekslari], izoh)
Q = [
    ("Svetoforning qizil signali nimani bildiradi?", ["Harakatlanish taqiqlanadi", "Ehtiyot bo'lib o'tish mumkin", "Tezlikni oshirish kerak", "Faqat yuk mashinalari o'tadi"], [0], "Qizil signalda stop-chiziq oldida to'xtash shart."),
    ("Yashil signal yonganda haydovchi nima qilishi mumkin?", ["Yo'l bo'sh ekaniga ishonch hosil qilib harakatni davom ettirish", "Hech qaerga qaramay tezlashish", "To'xtab turish majburiy", "Faqat chapga burilish"], [0], "Yashil signal ham yo'lning xavfsizligini tekshirishni bekor qilmaydi."),
    ("Sariq signal yonganda nima qilinadi?", ["Signal almashishiga tayyor bo'lib, xavfsiz to'xtashga tayyorlanish", "Tezlikni keskin oshirish", "Signalga e'tibor bermaslik", "Orqaga qaytish"], [0], "Sariq signal o'zgarish haqida ogohlantiradi."),
    ("Xavfsizlik kamarini qachon taqish kerak?", ["Harakatni boshlashdan oldin", "Faqat shahar tashqarisida", "Faqat tezlik yuqori bo'lganda", "Faqat yomg'irda"], [0], "Kamar harakat boshlanishidan oldin taqiladi."),
    ("Spirtli ichimlik ichgan haydovchi rul ortiga o'tirishi mumkinmi?", ["Yo'q, bu qat'iyan taqiqlanadi", "Ha, oz miqdorda bo'lsa", "Ha, agar yaqin masofa bo'lsa", "Ha, kechasi bo'lsa"], [0], "Mastlik reaksiyani sekinlashtiradi va avariya xavfini oshiradi."),
    ("Piyodalar o'tish joyiga yaqinlashganda haydovchi nima qilishi kerak?", ["Piyodalarga yo'l berishga tayyor bo'lib tezlikni kamaytirish", "Signal berib tezlashish", "Piyodalar o'tishini kutmasdan o'tib ketish", "Faqat chiroqni yoqish"], [0], "Piyodalar o'tish joyida piyodaga ustunlik beriladi."),
    ("Old tomondagi avtomobil bilan masofa qanday bo'lishi kerak?", ["Kutilmagan to'xtashda to'qnashmaslik uchun yetarli xavfsiz masofa", "Imkon qadar yaqin", "Masofa ahamiyatsiz", "Faqat 1 metr"], [0], "Tezlik oshgan sari masofa ham oshirilishi kerak."),
    ("Haydovchi rul ortida telefonni qo'lida ushlab gaplashishi mumkinmi?", ["Yo'q, bu diqqatni chalg'itadi va xavfli", "Ha, agar yo'l bo'sh bo'lsa", "Ha, agar tezlik past bo'lsa", "Ha, har doim"], [0], "Qo'lsiz aloqa vositasi ham diqqatni susaytirishi mumkin, imkon qadar foydalanmaslik kerak."),
    ("Quyidagilardan qaysi biri haydovchining diqqatini eng ko'p chalg'itadi?", ["Telefonda yozishmalar", "Yo'lga qarab borish", "Oyna va oynaklarni o'z vaqtida tekshirish"], [0], "Diqqatni chalg'ituvchi harakatlar avariya sabablaridan biridir."),
    ("Tuman yoki yomg'ir tufayli ko'rinish yomonlashganda nima qilinadi?", ["Tezlikni kamaytirish va yaqin yorug'likni yoqish", "Tezlikni oshirish", "Chiroqlarni o'chirish", "Qarama-qarshi yo'lakka chiqish"], [0], "Ko'rinish yomon bo'lganda tezlik ko'rish masofasiga mos bo'lishi shart."),
    ("Avtomobil yo'lda majburiy to'xtab qolsa, nima qilish kerak?", ["Avariya signalini yoqib, ogohlantiruvchi belgini qo'yish", "Hech narsa qilmaslik", "Chiroqlarni o'chirib qo'yish", "Yo'l o'rtasida qoldirib ketish"], [0], "Boshqa haydovchilarni o'z vaqtida ogohlantirish zarur."),
    ("Tartibga soluvchining ishorasi svetofor yoki belgilarga zid bo'lsa, qaysisiga amal qilinadi?", ["Tartibga soluvchi ishorasiga", "Svetoforga", "Yo'l belgisiga", "O'zim xohlaganimga"], [0], "Tartibga soluvchi ishoralari ustuvordir."),
    ("«STOP» belgisi oldida haydovchi nima qilishi shart?", ["To'liq to'xtash va yo'l berish", "Tezlikni biroz kamaytirish", "Signal berib o'tish", "Faqat atrofga qarash"], [0], "STOP belgisida to'liq to'xtash majburiy."),
    ("Maxsus signal bilan yaqinlashayotgan tez yordam mashinasiga nima qilinadi?", ["Yo'l berish", "Yo'lni to'sish", "Tezlashib oldinga o'tish", "Mutlaqo e'tibor bermaslik"], [0], "Maxsus transport vositalariga yo'l berish shart."),
    ("Charchagan yoki uyqusiragan haydovchi nima qilishi kerak?", ["To'xtab dam olish", "Musiqani baland qilish", "Tezroq yetib olishga harakat qilish", "Derazani ochib davom etish"], [0], "Charchoq reaksiyani keskin pasaytiradi."),
    ("Qarama-qarshi tomondan mashina yaqinlashganda uzoq yorug'lik bilan nima qilinadi?", ["Yaqin yorug'likka almashtiriladi", "Uzoq yorug'lik qoldiriladi", "Chiroqlar o'chiriladi", "Signal chalib turiladi"], [0], "Uzoq yorug'lik qarshi haydovchini ko'r qilib qo'yadi."),
    ("Ho'l yo'lda tormoz yo'li qanday o'zgaradi?", ["Uzayadi", "Qisqaradi", "O'zgarmaydi", "Nolga teng bo'ladi"], [0], "Ho'l qoplamada g'ildirak ilashishi kamayadi."),
    ("Velosipedchini quvib o'tishda haydovchi nimaga rioya qiladi?", ["Yetarli yon masofa qoldiradi", "Imkon qadar yaqin o'tadi", "Signal bilan cho'chitadi", "Tezlikni oshiradi"], [0], "Velosipedchi xavfsizligi uchun yon masofa zarur."),
    ("Bolani avtomobilda tashishda nima kerak?", ["Yoshi va bo'yiga mos maxsus o'rindiq yoki ushlagich", "Old o'rindiqda qo'lda ushlab o'tirish", "Hech narsa shart emas", "Orqa oynada o'tirish"], [0], "Bolalar uchun maxsus ushlagich zarur."),
    ("Tormoz tizimi nosoz bo'lsa, harakatlanish mumkinmi?", ["Yo'q, bunday transport vositasida harakat taqiqlanadi", "Ha, past tezlikda", "Ha, faqat shahar ichida", "Ha, ehtiyot bo'lsa"], [0], "Tormoz tizimi nosozligi eng jiddiy xavflardan biridir."),
    ("Temir yo'l kesishmasida shlagbaum yopilayotgan yoki yopiq bo'lsa nima qilinadi?", ["To'xtab kutish", "Tezda o'tib ketish", "Shlagbaumni aylanib o'tish", "Signal chalib o'tish"], [0], "Shlagbaum yopiq bo'lsa kesishmaga chiqish taqiqlanadi."),
    ("Ko'rinish cheklangan burilishda quvib o'tish mumkinmi?", ["Yo'q, xavfli", "Ha, tez bo'lsa", "Ha, signal bersa", "Ha, kechasi"], [0], "Qarshidan kelayotgan transportni ko'rmasdan quvib o'tish taqiqlanadi."),
    ("Yeyilgan shinalar qanday xavf tug'diradi?", ["Ilashish kamayadi va tormoz yo'li uzayadi", "Hech qanday xavf yo'q", "Yoqilg'i tejaladi", "Tezlik oshadi"], [0], "Shina holati yo'l xavfsizligiga bevosita ta'sir qiladi."),
    ("Orqaga harakatlanishdan oldin haydovchi nima qilishi kerak?", ["Orqada to'siq yoki odam yo'qligiga ishonch hosil qilish", "Darhol tezlashish", "Faqat oynaga qarash", "Signal chalmasdan harakatlanish"], [0], "Orqaga harakat ko'rinish cheklangani uchun ayniqsa xavfli."),
    ("Haydovchi o'zi bilan nimani olib yurishi shart?", ["Haydovchilik guvohnomasi va transport vositasi hujjatlarini", "Faqat pasportni", "Hech narsani", "Faqat sug'urta qog'ozini"], [0], "Tekshiruv talab qilinganda hujjatlar taqdim etiladi."),
]


def load(conn, cfg: Settings | None = None) -> dict:
    cfg = cfg or get_settings()
    f = conn.execute("SELECT id FROM users WHERE role IN ('developer','founder') ORDER BY role='developer' DESC, id LIMIT 1").fetchone()
    if not f:
        raise SystemExit("Avval Dasturchi akkauntini yarating: python -m app.seed")
    f = f[0]
    if conn.execute("SELECT 1 FROM users WHERE username='ali'").fetchone():
        return {"skipped": True}
    branch = founder.create_branch(conn, f, "Markaziy filial (demo)", "Toshkent", None)["id"]
    course = structure.create_course(conn, f, "B toifa (demo)", "B", 90)["id"]
    finance.set_price(conn, f, course, 2_500_000)
    g1 = structure.create_group(conn, f, branch, "B-01 (demo)", course)["id"]
    g2 = structure.create_group(conn, f, branch, "B-02 (demo)", course)["id"]
    people = [("ustoz1", "teacher", "Bobur", "Karimov", "1990-05-10", None), ("ustoz2", "teacher", "Sardor", "Aliyev", "1988-01-02", None),
              ("ali", "student", "Ali", "Valiyev", "2005-03-21", "2026-11-01"), ("vali", "student", "Vali", "Hasanov", "2004-07-15", "2026-11-01"),
              ("sami", "student", "Sami", "Qodirov", "2003-02-11", "2026-11-05")]
    ids = {}
    for u, role, fn, ln, bd, cs in people:
        ids[u] = founder.create_user(conn, cfg, f, username=u, password=DEMO_PASSWORD, role=role, first_name=fn, last_name=ln,
                                     birth_date=bd, course_start_date=cs)["id"]
    structure.assign_teacher(conn, f, g1, ids["ustoz1"])
    structure.assign_teacher(conn, f, g2, ids["ustoz2"])
    for u, g in (("ali", g1), ("vali", g1), ("sami", g2)):
        structure.enroll_student(conn, f, ids[u], course, branch, g)
    cat = content.create_category(conn, f, CATEGORY)["id"]
    items = [{"text": t, "options": [{"key": "ABCDEFGH"[i], "text": o} for i, o in enumerate(opts)],
              "correct": ["ABCDEFGH"[i] for i in cor], "explanation": ex} for t, opts, cor, ex in Q]
    content.import_questions(conn, f, items, cat, True)
    prof = founder.create_exam_profile(conn, f, name=PROFILE_NAME, category="B", question_count=10, duration_seconds=600, pass_threshold=8, allowed_errors=2)["id"]
    founder.publish_exam_profile(conn, f, prof, "DEMO ma'lumot — rasmiy manba emas, faqat sinov uchun")
    return {"skipped": False, "questions": len(items), "students": 3, "teachers": 2}


def main() -> None:
    cfg = get_settings()
    conn = connect(cfg.db_path)
    init_db(conn)
    r = load(conn, cfg)
    if r["skipped"]:
        print("Demo ma'lumotlar allaqachon mavjud ('ali' akkaunti topildi) — hech narsa o'zgartirilmadi.")
    else:
        print(f"Demo yuklandi: {r['questions']} savol, {r['teachers']} ustoz, {r['students']} o'quvchi. Parol: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
