# Barkamol Avto Maktab — nazariy ta'lim platformasi

Avtomaktab o'quvchilari uchun test/imtihon, ustozlar uchun kontent va guruh boshqaruvi, Founder uchun moliya va nazorat tizimi.
Texnik spetsifikatsiya v2.0 + v2.1 asosida. **FastAPI + SQLite (WAL) + HTML/CSS/Vanilla JS**, interfeys o'zbekcha, mobilga moslashgan, light/dark rejim.

---

> **Serverga deploy:** to'liq qadamlar `DEPLOY.md` faylida.

## 1. Nimalar bor

**Umumiy**
- Login = `username`, parol = `password`. Ochiq ro'yxatdan o'tish yo'q — akkauntni faqat Developer (Founder, Developer) yoki Founder (ustoz, o'quvchi) yaratadi.
- Akkaunt ma'lumotlari: o'quvchi va ustoz uchun ism, familiya, tug'ilgan sana; o'quvchi uchun kursni boshlagan sana.
- **Parollarni Founder/Developer tayinlaydi** va foydalanuvchiga aytadi; birinchi kirishda almashtirish so'ralmaydi. Parol esdan chiqsa, Founder/Developer yangisini tayinlaydi (Foydalanuvchilar → «Parol»). Parol uzunligi: o'quvchi/ustoz ≥ 8, Founder/Developer ≥ 12 belgi.
- **Bitta akkaunt = bitta faol sessiya.** Boshqa qurilmadan kirilsa, eski sessiya tugatiladi va yangisiga o'tiladi (eski qurilma sababi bilan xabar oladi).
- **Rollar:** Developer (eng yuqori: hamma turdagi akkauntlarni, jumladan Founder'ni yaratish/bloklash/o'chirish/tiklash, savatni butunlay tozalash) → Founder (ustoz va o'quvchilarni boshqaradi, hamma kontent) → Ustoz → O'quvchi. Oxirgi faol Developer'ni bloklab bo'lmaydi.
- **Bosh sahifa va kabinet:** `/` — landing, `/app` — kirish va kabinet. Mobilda menyu 3 chiziq tugmasi ostida; test paytida panel yashiriladi.
- **Reyting (XP):** to'g'ri javob +1 (kuniga 30 gacha), xatoni tozalash +4, kunlik faollik +3, test yakuni +3, topshirish +10, 100% natija +8. «Shu hafta» har dushanba 0 dan boshlanadi; «Hammasi» — faolsiz bo'lsangiz ball kamayadi (2 kun kechiriladi, keyin ~3%/kun). Top-50: guruh / filial / umumiy.
- **Ma'lumotlar `data/` papkasida** (loyiha ildizida): `data/db/barkamol.db` va `data/media/`. Kod bilan aralashmaydi: zaxira = shu papka, ko'chirish = shu papkani nusxalash. Eski `backend/data/` bo'lsa, birinchi ishga tushishda avtomatik ko'chiriladi.
- **Ustoz:** guruhdagi eng ko'p xato savol ustiga bosib to'liq ko'rish; «Test yechish» bo'limida o'quvchilar bilan birga mashq (saqlanmaydi, reytingga ta'sir qilmaydi); o'quvchi profilida test ishlashga sarflangan jami vaqt (7/30 kun ham).
- **Profil, do'stlar va medallar:** menyu → «Do'stlar» (ism/familiya bo'yicha qidiruv, so'rovlar, do'stlar). Profilda statistika va 14 ta medal (1–8+ daraja, avtomatik beriladi). Login boshqalarga ko'rinmaydi, tug'ilgan kun — o'quvchi xohishiga ko'ra. Developer: «Medallar» sahifasida chegaralarni sozlaydi.
- **Battle (ko'p ishtirokchili viktorina):** menyu → «Battle». Istalgan o'quvchi Battle yaratadi (savollar soni 5–40, vaqtli/vaqtsiz, Accuracy yoki Kahoot rejimi), boshqalar lobbydan qo'shiladi, faqat yaratuvchi boshlaydi (kamida 2 kishi). Natijalar hamma tugatmaguncha hech kimga ko'rinmaydi; nofaol o'quvchi 2 daqiqadan keyin avtomatik yakunlanadi, yaratuvchi nofaol bo'lsa Battle tugatiladi. Tarix — Profil sahifasida (oxirgi 20 ta).
- **Profil:** menyudagi ismni bosing; ma'lumotlar faqat o'qish uchun, rasmni o'zingiz boshqarasiz.
- **Savat:** o'chirilgan savol, test, dars, material, bilet va yo'l belgisi savatga tushadi (o'quvchilarga ko'rinmaydi). Tiklash — ustoz (o'zinikini), Founder, Developer. Butunlay o'chirish — faqat Developer; natijalar tarixida ishlatilgan savol/test butunlay o'chirilmaydi.
- Himoya: HttpOnly cookie, CSRF token, login rate limit, rol tekshiruvi har endpointda, qat'iy CSP sarlavhalari, audit jurnali.

**O'quvchi:** bosh sahifa (kurs, statistika, topshiriqlar), mashq rejimi (darhol javob va izoh), imtihon rejimi (taymer, javoblar faqat topshirgandan keyin ko'rinadi, sahifa yangilansa davom etadi), natijalar tahlili, darslar, davomat, to'lov va qarzdorlik, xabarlar.

**Ustoz:** o'z guruhlari, o'quvchilar natijasi va qiyin mavzular, davomat belgilash, savol/test/dars yaratish, guruhga topshiriq berish. Boshqa guruhlarni ko'ra olmaydi.

**Founder:** boshqaruv paneli, foydalanuvchilar, filial/kurs/guruh/yozilish, kurs narxlari, shartnoma va to'lovlar (qaytarish, qarzdorlar CSV), xarajatlar, moliyaviy hisobot, imtihon profillari, tasdiqlash navbati, e'lonlar, sozlamalar, audit jurnali.

**Moliya qoidalari:** butun UZS; to'lov o'chirilmaydi (xato qaytarish yozuvi bilan tuzatiladi); qoldiqdan ortiq to'lov rad etiladi; narx o'zgarsa eski shartnomalar o'zgarmaydi; takroriy bosish to'lovni ikki marta yozmaydi.

**Media (rasm, GIF, video, PDF):** savol (test), dars, material, e'lon va ustozning guruhga xabarida fayl biriktirish mumkin. Fayl turi mazmunidan aniqlanadi (JPG/PNG/WebP — 5 MB, GIF — 10 MB, MP4/WebM — 50 MB, PDF — 20 MB; SVG/HTML rad etiladi), bir xil fayl diskda bir marta saqlanadi, manba/litsenziya izohi yoziladi. Fayllar `backend/data/media/` ichida (`BAM_MEDIA_DIR`) — zaxiraga shu papkani ham qo'shing. Savolga rasm/GIF/video imtihon boshlanganda urinishga muzlatiladi.

**Yangi o'quv funksiyalari (References v2):**
- **Biletlar** (REF-01): 5–100 savoldan bilet, versiyalanadi, o'quvchi darhol javob yoki natija yakunda rejimini tanlaydi.
- **Xatolar ro'yxati** (REF-04): noto'g'ri javob ro'yxatga tushadi; ketma-ket 3 marta to'g'ri javobdan keyin «o'zlashtirildi»; imtihon natijasi faqat topshirilgandan keyin qayd etiladi.
- **Marafon** (REF-05): 20/50/100/200 savol, taymersiz, erkin navigatsiya, natija yakunda. **Kunlik o'rganish** (REF-03): maqsadga mos savollar (yarmigacha faol xatolardan).
- **Maqsad, haftalik progress, ketma-ket kunlar** (REF-07/11), **mavzu kesimida tahlil** (REF-08), bosh sahifada bugungi reja / zaif mavzular / darsni davom ettirish.
- **Yo'l belgilari kutubxonasi** (REF-09): guruh, rasm, ma'no, o'xshash belgilar, belgi bo'yicha test (Founder boshqaradi).
- **Dars mini-testi** (REF-10), **savol sifati** (20.5): normativ asos, tekshiruvchi va sana, «qayta ko'rib chiqish talab qilinsin» (bunday savollar rasmiy imtihon simulyatsiyasiga tushmaydi).
- Bajarilmagan (hujjatda v2.0/ixtiyoriy): do'stlar musobaqasi (REF-12), instruktorlar katalogi (REF-13), eslatma bildirishnomalari (hozir faqat sozlama saqlanadi).
- **Biriktirish markazi** (1.3.0): dars/material/test jadvalida «Guruhlar» ustuni (qaysi guruhlarga biriktirilgani), belgilab ko'plab elementni ko'p guruhga bir yo'la biriktirish/olib tashlash, testlarni ommaviy topshirish va topshiriqni bekor qilish.
- **Foydalanish statistikasi** (1.4.0): Tizim → Statistika — onlayn kimlar, kunlik/haftalik/oylik va tanlangan sana hisoboti; ro'yxatlarda onlayn/oxirgi faollik.

**Kontent qoidasi:** ustoz yaratgan savol/test/dars Founder tasdig'idan keyin nashr qilinadi (Tizim → Sozlamalar'da «ustoz mustaqil nashr qila oladimi» ni o'zgartirish mumkin).

---

## 2. MUHIM: ishga tushirishdan oldin bilishingiz kerak

1. **Savollar bazasi yo'q.** Demo yuklasangiz, 25 ta *namunaviy* savol qo'shiladi — ular **haqiqiy imtihon savollari emas**. Rasmiy bazani qonuniy yo'l bilan olib, import qilish (Savollar → «JSON import») sizning vazifangiz.
2. **Imtihon parametrlari tasdiqlanmagan.** «NAMUNA» profillar (20 savol / 25 daqiqa / o'tish 18 va A1 uchun 16) hujjatdan olingan va rasmiy manba bilan tekshirilmagan. Ular qoralama holatida turadi, o'quvchilarga ko'rinmaydi. Imtihon profillari bo'limida qiymatlarni tekshirib, manbani ko'rsatib nashr qiling.
3. **Spetsifikatsiya 17.1-bandidagi ochiq masalalar** hal qilinmagan; ular uchun Founder o'zgartira oladigan defaultlar qo'yilgan (Tizim → Sozlamalar).
4. **Sinov holati.** Servislar qatlami va barcha biznes qoidalar 105 ta avtomatik testdan o'tgan. Frontend haqiqiy brauzerda (Chromium) Founder, ustoz va o'quvchi ssenariylari bo'yicha sinalgan, ball hisoblash to'g'riligi tekshirilgan. Lekin FastAPI kutubxonasining o'zi men ishlagan muhitda o'rnatilmagan edi, shuning uchun API qatlami uning o'rniga qo'yilgan stub bilan sinalgan. Birinchi ishga tushirishda kichik moslik xatosi chiqishi mumkin: terminaldagi xabarni yuborsangiz, tuzatiladi.
5. **Yuklama sinovi, HTTPS va zaxira** production'dan oldin o'zingiz (yoki hosting tomonida) sozlanishi kerak (9-bo'lim).

---

## 3. Kerakli dasturlar (Windows)

1. **Python 3.11+** — https://www.python.org/downloads/ (o'rnatishda **«Add python.exe to PATH»** ni belgilang). Tekshirish: `python --version`
2. **Visual Studio Code** — https://code.visualstudio.com/ va unga **Python** kengaytmasi (Extensions → «Python»).
3. Brauzer (Chrome/Edge).

---

## 4. Tez yo'l (Windows): ikki fayl

1. Zipni oching (masalan `C:\barkamol`).
2. `setup.bat` ni ikki marta bosing. U kutubxonalarni o'rnatadi, Developer login va parolni so'raydi (parol kamida 12 belgi; Founder'ni xohlasangiz shu yerda, bo'lmasa keyin Developer panelidan yaratasiz), so'ng demo ma'lumot yuklashni taklif qiladi (sinash uchun `h` deb javob bering).
3. `run.bat` ni ikki marta bosing — brauzer ochiladi: **http://127.0.0.1:8000**
4. To'xtatish: qora oynada `Ctrl+C`.

### Demo akkauntlar (faqat demo yuklangan bo'lsa)
| Rol | Login | Parol |
|---|---|---|
| Developer / Founder | siz kiritgan | siz kiritgan |
| Ustoz | `ustoz1`, `ustoz2` | `Demo12345` |
| O'quvchi | `ali`, `vali`, `sami` | `Demo12345` |

Production'da demo ma'lumotni **yuklamang** (yoki bazani tozalang).

---

## 5. VS Code'da qo'lda (debug bilan)

1. VS Code → **File → Open Folder…** → `barkamol` papkasi.
2. **Terminal → New Terminal** (PowerShell):
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r ..\requirements.txt
$env:BAM_DEVELOPER_USERNAME = "dev"
$env:BAM_DEVELOPER_PASSWORD = "KuchliParol-2026"
python -m app.seed
python -m app.demo          # ixtiyoriy
uvicorn app.main:app --reload
```
3. Debug: **Ctrl+Shift+D → «Barkamol: FastAPI» → F5** (avval `python -m app.seed` bajarilgan bo'lsin).
4. Interpretator so'rasa: **Ctrl+Shift+P → «Python: Select Interpreter» → `backend\.venv`**.
5. `Activate.ps1` «running scripts is disabled» desa, bir marta: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

**macOS/Linux:** `python3 -m venv .venv && source .venv/bin/activate`, qolgan buyruqlar bir xil (`$env:X=` o'rniga `export X=...`).

---

## 6. Birinchi marta nimani sinab ko'rish

1. Developer bilan kiring → **Foydalanuvchilar → + Founder**. Founder bilan kiring → **Tuzilma**: filial, kurs, guruh yarating; **Kurslar → Narx belgilash**.
2. **Foydalanuvchilar** → «+ O'quvchi» → **Kursga yozish** (shartnoma avtomatik yaratiladi) → **Moliya** → shartnomani ochib to'lov kiriting.
3. **Savollar** → yangi savol yoki JSON import → **Testlar** → test yarating, nashr qiling → «Topshiriq berish».
4. O'quvchi bilan kiring (alohida brauzer oynasi): topshiriq, mashq va imtihonni bajaring.
5. **Bitta sessiya qoidasi:** o'quvchi bilan kirib turing, Inkognito oynada shu akkauntga kirishga urining — «Bu akkaunt boshqa qurilmada faol…» chiqadi.
6. Ustoz bilan kiring: guruh, davomat, natijalar, dars yaratish (Founder **Tasdiqlash** bo'limida tasdiqlaydi).

---

## 7. Buyruq satri vositalari (`backend` papkasida, `.venv` faol)

```powershell
python -m app.manage create-student --username ali --password Parol1234 --first-name Ali --last-name Valiyev --birth-date 2005-03-21 --course-start-date 2026-11-01
python -m app.manage create-teacher --username ustoz1 --password Parol1234 --first-name Bobur --last-name Karimov --birth-date 1990-05-10
python -m app.manage list-users [--role student]
python -m app.manage reset-password --username ali --password YangiParol123
python -m app.manage force-logout --username ali
python -m app.manage check            # ishga tushirishdan oldingi tekshiruv (OK/OGOHLANTIRISH/XATO)
python -m app.manage media-gc [--apply]   # ishlatilmagan yuklangan fayllarni topish/o'chirish
python -m pytest                      # testlar (kutilgan: 73 passed)
```
Sanalar `YYYY-OO-KK` ko'rinishida.

---

## 8. Muammolar va yechimlar

| Muammo | Yechim |
|---|---|
| `python` topilmadi | Python o'rnatishda PATH belgilanmagan. Qayta o'rnating yoki `py -m venv .venv` |
| `No module named 'fastapi'` | `(.venv)` faol emas yoki `pip install -r ..\requirements.txt` bajarilmagan |
| `No module named 'app'` | `backend` papkasida bo'lishingiz kerak (`cd backend`) |
| «Bu akkaunt boshqa qurilmada faol» | Boshqa oynada «Chiqish» bosing yoki: `python -m app.manage force-logout --username ...` |
| Brauzerda eski ko'rinish | `Ctrl+F5` |
| Port 8000 band | `uvicorn app.main:app --reload --port 8001` |
| Hammasini noldan boshlash | Serverni to'xtating, `backend\data` papkasini o'chiring, `python -m app.seed` |

---

## 9. Production (Linux server, Ubuntu) va yangilash

**Birinchi o'rnatish** (bir marta):
```
scp barkamol.zip root@SERVER:/root/
ssh root@SERVER
unzip -q barkamol.zip && sudo bash barkamol/deploy/install.sh barkamol.zip
```
Skript foydalanuvchi, venv, systemd xizmati, kunlik zaxira (cron) ni o'rnatadi va Founder + Developer loginlarini so'raydi. Keyin `deploy/nginx.conf` bo'yicha Nginx + HTTPS (Let's Encrypt) sozlang (`client_max_body_size 60m;`).

**Yangilash** (yangi funksiya yoki xato tuzatish — qayta o'rnatish SHART EMAS):
```
scp barkamol.zip root@SERVER:/root/
ssh root@SERVER
sudo bash /opt/barkamol/current/deploy/update.sh /root/barkamol.zip
```
- Baza, yuklangan fayllar va `/etc/barkamol.env` o'zgarmaydi. Sxema o'zgarishlari (yangi jadval/ustunlar) ilova ishga tushganda avtomatik qo'llanadi.
- Skript: zip tekshiruvi → baza zaxirasi (`/opt/barkamol/data/backups/pre-update-*.db`) → yangi kod bazaning nusxasida sinovdan o'tadi → almashtirish → sog'liq tekshiruvi. Muammo bo'lsa **avtomatik eski versiyaga qaytadi**.
- Qo'lda orqaga qaytish: `sudo bash /opt/barkamol/current/deploy/rollback.sh`.
- Bir xil versiya raqamli zip rad etiladi (`--force` bilan majburlash mumkin). Har safar `APP_VERSION` (`backend/app/__init__.py`) oshirilgan zip beriladi — shu uchun Yordam sahifasida yangilanishlar tarixi ko'rinadi.
- Eslatma: update.sh ni serverda ishlatganingizda baza fayli (`*.db`) zip ichida bo'lmasligi kerak (rad etiladi).

Papkalar: `/opt/barkamol/current` (joriy kod), `/opt/barkamol/releases/` (oxirgi 5 versiya), `/opt/barkamol/data` (baza, media, zaxira), `/etc/barkamol.env` (sozlamalar).

Qo'shimcha: `python -m app.manage check` (ishga tushirishdan oldin XATO'lar yo'qolishi kerak), yuklama sinovi `python ../scripts/loadtest.py --users 50 --password ...` (serveringizda; maqsad p95 < 1 s, xato 0). Bitta worker va SQLite shu miqyosga mo'ljallangan.

---

## 10. Sozlamalar (muhit o'zgaruvchilari)

| O'zgaruvchi | Standart | Izoh |
|---|---|---|
| `BAM_DATA_DIR` | `<loyiha>/data` | Barcha ma'lumot papkasi (`db/`, `media/`, `backups/`) |
| `BAM_DB_PATH` | `<data>/db/barkamol.db` | Baza fayli (odatda kerak emas) |
| `BAM_SESSION_TTL_MIN` | 720 | Sessiyaning umumiy muddati (daqiqa) |
| `BAM_SESSION_IDLE_MIN` | 120 | Harakatsizlik muddati |
| `BAM_MAX_FAILED_LOGINS` | 5 | Noto'g'ri urinishlar chegarasi |
| `BAM_LOCKOUT_WINDOW_MIN` | 15 | Bloklash oynasi |
| `BAM_COOKIE_SECURE` | 0 | HTTPS'da `1` |
| `BAM_MEDIA_DIR` | `<data>/media` | Yuklangan fayllar papkasi |
| `BAM_DOCS` | 1 | Productionda `0` (API hujjatini yashirish) |

---

## 11. Tuzilma

```
barkamol/
├─ setup.bat  run.bat  requirements.txt  README.md
├─ deploy/                  systemd, nginx, backup
├─ .vscode/launch.json
├─ frontend/                index.html, css/app.css, js/{core,app,student,teacher,founder,content}.js
└─ backend/
   ├─ app/
   │  ├─ main.py  config.py  db.py  deps.py  security.py  errors.py
   │  ├─ seed.py  demo.py  manage.py
   │  ├─ routers/            auth, founder, content, teacher, student, battles, social, notifications, media
   │  └─ services/           auth, founder, structure, finance, content, exam, battles, achievements, social, teacher, student, reports, notify, settings, audit
   └─ tests/                 test_core.py, test_platform.py, test_battles.py, test_social.py, ...
```

## Litsenziyalar
Ikonkalar: [Phosphor Icons](https://phosphoricons.com) (MIT). Dizayn: iOS «suyuq shisha» uslubi, `frontend/css/tokens.css` va `glass.css`.

## Xavfsizlik
Batafsil: [SECURITY.md](SECURITY.md).
