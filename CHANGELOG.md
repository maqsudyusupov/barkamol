# O'zgarishlar

## 2.3.0 — xavfsizlik auditi va mustahkamlash (tezlikni yo'qotmasdan)
- **Yangi yengil himoya qatlami** (`app/guard.py`, sof ASGI — avvalgi `BaseHTTPMiddleware`dan tezroq): qat'iy CSP (Google Fonts ruxsati olib tashlandi, `base-uri/object-src/form-action`), HSTS (HTTPS'da), Permissions-Policy, COOP/CORP, `Server` sarlavhasi yashirildi; so'rov hajmi limiti (JSON 1 MB); Origin tekshiruvi (CSRF'ga qo'shimcha); RAMdagi tezlik limiti — **sessiya bo'yicha** (sinfdagi o'quvchilar bir-birini bloklamaydi) va keng IP chegarasi.
- **Brute-force:** bloklash endi login+IP bo'yicha (begona odam o'quvchini bloklab qo'ya olmaydi), taqsimlangan hujum va "password spraying"ga qarshi alohida chegaralar.
- **Parol:** Argon2id OWASP parametrlariga (19 MiB) tushirildi — arzon serverda ko'p kirish xotirani to'ldirmaydi; bir vaqtda hisoblash 3 ta bilan cheklangan; eski hash kirishda avtomatik yangilanadi.
- **Fayl yuklash:** diskka oqim bilan (RAMda 50 MB ushlanmaydi), tur limiti darhol qo'llanadi, nom tozalanadi.
- Cookie HTTPS'da avtomatik `Secure`; CSRF tokeni doimiy vaqtda solishtiriladi; kutilmagan xatolar umumiy xabar bilan (ichki tafsilot yo'q); API hujjati standart yopiq.
- Eski login urinishlari va sessiyalar avtomatik tozalanadi (baza o'smaydi).
- Klient: `h()` `javascript:`/`data:` havolalarni qo'ymaydi.
- Deploy: nginx'da tezlik chegaralari, slowloris timeout'lari, yashirin fayllar yopiq, yuklash uchun alohida limit; systemd sandbox kuchaytirildi; ma'lumot papkasi 700/600. Yangi `SECURITY.md`.
- Testlar: 202 → 215 (yangi xavfsizlik testlari).

## 2.2.0 — Apple «Liquid Glass»: neytral ranglar, haqiqiy sinish, moslashuvchan sifat
- **Ranglar:** Apple falsafasi — grafit, ko'mir, muz va kumush; bitta yumshoq po'lat-ko'k aksent. To'yingan pushti/binafsha gradientlar olib tashlandi. Tun rejimi asosiy.
- **Material:** yuqori yaltirash, yupqa Fresnel qirra (yuqori-chap yorqin, pastki-o'ng sovuq), pastki yumshoq nur, qalinlik illyuziyasi. Qatlamlar: fon → blur → shisha → yaltirash → qirra → mazmun → hover nuri → zarralar.
- **Sinish (refraction):** yuqori darajadagi Chromium qurilmalarda tepa va pastki panellar ostidagi tasvir chetlarda SVG siljitish xaritasi bilan haqiqiy egiladi.
- **Harakat:** Apple easing (`cubic-bezier(.32,.72,0,1)`); tugma hover'da qalinlashadi va yorug'lik o'tadi, bosilganda tabiiy siqiladi; kursor ostidagi kartaga yorug'lik tushadi; fon sekin «nafas oladi»; sahifa almashganda yumshoq paydo bo'lish; landing'da chuqurlik (scroll) va yorug'lik zarralari. Hammasi faqat transform/opacity (GPU).
- **Moslashuvchan sifat (`js/quality.js`):** qurilma xotirasi/yadrolari/tarmoq/«Trafik tejash», `prefers-reduced-motion` va kadr tezligi o'lchovi bo'yicha `q-high / q-mid / q-low` avtomatik tanlanadi; sekin bo'lsa daraja tushiriladi va eslab qolinadi. Past darajada blur, soya va animatsiyalar o'chadi, ko'rinish toza qoladi. O'rta darajada bir vaqtda faqat bitta blur qatlami.
- Ochiq sahifa bo'limlari `content-visibility` bilan (ekrandan tashqari qismlar chizilmaydi). Kartalarda blur yo'q.
- Qo'lda boshqarish: `localStorage.bam_q = "high|mid|low"` va `bam_q_lock = "1"`.
- Testlar: 202 ta.

## 2.1.0 — tabiiyroq suyuq shisha, yangi ranglar, tun rejimi asosiy, yengil ishlash
- **Tun rejimi asosiy** (birinchi kirganda tun; kun rejimi tugma bilan). Ochiq sahifa va platforma bitta tanlovni eslab qoladi.
- **Yangi ranglar:** Pinterest/aesthetic pastel palitra — binafsha-periwinkle, pushti, shaftoli, mint; tunda aurora fon, kunda och lavanda fon. Tugma, tab va progress satrlari gradientli.
- **Tabiiyroq suyuq shisha:** yuqoridan yaltirash, rangli (pushti/ko'k) sinish qirralari, pastki yorug' nur, shisha yulduz bezagi, doira ikonkali menyu, yo'l-yo'l progress satrlari.
- **Tezlik:** kartalarda blur olib tashlandi (faqat tepa panel, pastki panel, menyu, oyna va xabarda qoldi), blur kuchi kamaytirildi. Kuchsiz Android (≤4 yadro yoki ≤3 GB xotira), 2G/3G va «Trafik tejash»da yengil rejim avtomatik yoqiladi: blur yo'q, bitta arzon fon gradienti.
- **Telefon:** tepadagi 3 chiziqli tugma olib tashlandi — menyu pastdagi «Yana» orqali ochiladi va pastdan chiqadigan katta 3 ustunli tugmalar ko'rinishida. Takroriy «Profil» bandi olib tashlandi (profil — menyu tepasidagi ism/avatar). Maydonlar va tugmalar kattalashtirildi.
- Testlar: 202 ta.

## 2.0.0 — yangi dizayn: iOS «suyuq shisha» (Liquid Glass)
- **Butunlay yangi dizayn va ranglar:** shaffof shisha kartalar, xira (blur) fon, tinch gradient dog'lar, kapsula tugmalar, segmentli tablar, suzuvchi shisha sarlavha. Kun va tun rejimi yangilandi (iOS tizim ranglari).
- **Ochiq sahifa va o'quv platformasi endi bir xil dizaynda** va bitta umumiy rang/dizayn fayli (`css/tokens.css`) ishlatadi. Kun/tun tanlovi ikkala sahifada umumiy.
- **Qulay boshqaruv:** kompyuterda doimiy yon menyu; telefonda pastki panel (Asosiy, Test, Darslar, Reyting… «Yana» — to'liq menyu); katta bosiladigan tugmalar; ochiq sahifada telefon uchun pastki «Qo'ng'iroq / Kabinet» paneli.
- **Ikonkalar:** barcha menyu bandlari, tugmalar va tablar oldida ikonka. Avval emoji bo'lgan joylar (olov, kubok, medallar, bellashuv, belgilar…) haqiqiy vektor ikonkalarga almashtirildi — avtomatik, hamma sahifada.
- Ikonkalar: Phosphor Icons (MIT litsenziya, phosphoricons.com), `frontend/js/icons.js`. Tashqi shrift (Google Fonts) olib tashlandi — sahifa tezroq yuklanadi, tizim shrifti ishlatiladi.
- Yengil rejim (kuchsiz qurilmalar) uchun blur o'chirilgan, oddiy yuzalar ishlatiladi.
- 404 sahifa ham yangilandi. Backend o'zgarmagan, testlar: 202 ta.

## 1.4.1 — o'quvchilar bir-birining onlayn holatini ko'radi
- **Telegram uslubida:** o'quvchi onlayn bo'lsa avatar yonida yashil chiroq va «onlayn» yozuvi; bo'lmasa chiroq yo'q, o'rniga «5 daqiqa / 3 soat / 2 kun / 1 oy oldin onlayn edi». Ustiga olib borilsa (yoki bosilsa) aniq vaqt chiqadi: bugun bo'lsa «bugun 14:32», eski bo'lsa sanasi bilan «05.12.2026 14:32».
- Ko'rinadigan joylar: qidiruv natijalari, do'stlar ro'yxati, boshqa o'quvchi profili.
- **Maxfiylik:** Profil → Maxfiylikda «Onlayn holatim va oxirgi faolligimni ko'rsatish» (standart: yoqilgan). O'chirsa boshqalarga hech narsa ko'rinmaydi. Ustoz va Boshqaruvchi baribir ko'radi.
- Xodim ro'yxatlarida ham eski vaqtlar «oy/yil oldin» ko'rinishida, aniq vaqt ustiga olib borilganda.
- Testlar: 202 ta.

## 1.4.0 — foydalanish statistikasi va onlayn holat
- **Tizim → Statistika** (faqat Boshqaruvchi va Dasturchi): hozir onlayn kimlar (30 soniyada yangilanadi), bugun / kecha / 7 kun / 30 kun ko'rsatkichlari (faol foydalanuvchi, kirishlar, faol vaqt, o'rtacha, rollar bo'yicha), **tanlangan sana** uchun to'liq hisobot (← → bilan kunlarni almashtirish): soatlar bo'yicha faollik diagrammasi, qurilmalar (Android, iPhone, Windows…), yangi akkauntlar, eng faol foydalanuvchilar. Kunlik (30 kun), haftalik (12 hafta), oylik (12 oy) dinamika. Hamma ko'rsatkichni «faqat o'quvchilar / ustozlar / xodimlar» bo'yicha filtrlash mumkin.
- **Onlayn va oxirgi faollik:** foydalanuvchilar ro'yxatida (Boshqaruvchi/Dasturchi), ustozning guruh o'quvchilari ro'yxatida va o'quvchi sahifasida «● Onlayn» yoki «3 soat oldin». Onlayn — oxirgi 5 daqiqada faol va tizimdan chiqmagan.
- Boshqaruv paneli bosh sahifasida «Hozir onlayn» va «bugun kirgan».
- Faollik yozuvi mavjud sessiya yangilanishiga ulangan (daqiqada bir marta) — qo'shimcha yuk deyarli yo'q. Eski bazalar uchun statistika sessiyalar tarixidan bir marta avtomatik tiklanadi.
- Yangi: `GET /founder/usage?date=&role=`, `GET /founder/usage/online`. Testlar: 201 ta.

## 1.3.2
- **Tuzatish:** akkauntni bloklash/faollashtirish/o'chirish «Kiritilgan ma'lumotlar noto'g'ri yoki to'liq emas» xatosini berardi: `founder` routerida ikkita `StatusIn` modeli bir xil nom bilan e'lon qilingan edi va ikkinchisi (imtihon profili uchun) birinchisini bosib ketgan. Imtihon profili modeli `ExamStatusIn` deb ajratildi.

## 1.3.1 — bloklangan akkaunt ekrani
- **Bloklangan o'quvchi/ustoz endi login qila oladi**, lekin hech qanday ma'lumot ko'rmaydi: ekranda «Akkauntingiz bloklangan» xabari, «Yordam sahifasiga o'tish», «Qayta tekshirish» va «Chiqish» tugmalari. Yordam sahifasidan boshqa sahifa ochilmaydi (menyuda ham faqat shular).
- Server tomonda ham yopiladi: bloklangan akkaunt faqat `/auth/me`, `/auth/logout`, Yordam sahifasi va undagi rasmlarni ola oladi, qolgan hamma so'rovlar 403 (`account_blocked`). Xabarnoma va popup so'rovlari yuborilmaydi.
- Bloklash paytida joriy sessiyalar avvalgidek tugatiladi; blok olib tashlansa «Qayta tekshirish» yetarli.
- Boshqaruvchi/Dasturchi bloklansa va o'chirilgan (arxiv) akkauntlar avvalgidek kira olmaydi.
- Testlar: 195 ta.

## 1.3.0 — Biriktirish markazi
- **Qaysi guruhlarga biriktirilgani ko'rinadi:** darslar, materiallar va testlar jadvalida yangi «Guruhlar» ustuni (kichik belgilar; bosilsa boshqarish oynasi). Testlarda holat ranglari: ochiq / kutilmoqda / yopilgan.
- **Belgilab ko'plab biriktirish:** qatorlarni belgilang (yoki «Sahifadagisini tanlash») → «Biriktirish» → guruhlarni tanlang. Bir vaqtda ko'p dars/material/testni ko'p guruhga biriktirish yoki olib tashlash mumkin. Tanlov sahifalar almashganda saqlanadi.
- **Bitta element:** guruhlar oldindan belgilangan holda ochiladi — belgini olib tashlasangiz guruhdan chiqariladi.
- **Testlar:** ko'p test × ko'p guruhga bir yo'la topshiriq (boshlanish/tugash, urinishlar, o'tish foizi). Faol topshirig'i bor guruhga takror berilmaydi. «Topshiriqlar» oynasida har birini bekor qilish: urinish bo'lmasa o'chadi, bo'lsa darhol yopiladi.
- Ustoz faqat o'z guruhlariga biriktiradi/olib tashlaydi. Xabarnoma faqat yangi biriktirishlar uchun va guruhga bittadan yuboriladi (takror yo'q).
- Yangi API: `/content/assign/targets|overview|bulk|tests`, `/content/test-assignments/{id}/revoke`. Eski endpointlar saqlangan.
- Mobil jadval kartochkalarida belgilash katagi to'g'ri ko'rinadi.
- Testlar: 194 ta.

## 1.2.0 — tezlik va yengillik
- **Sahifalar tezroq ochiladi:** kabinet endi faqat rolga kerakli skriptlarni yuklaydi (o'quvchi ~40% kam kod oladi, kirish sahifasi esa bor-yo'g'i 2 ta fayl). Skriptlar parallel yuklanadi, tartib bilan bajariladi.
- **Landing:** yuklanish ekranining sun'iy 1,5 soniyalik kutishi 0,35 soniyaga qisqartirildi.
- **Server:** har so'rovda yangi baza ulanishi ochilmaydi — tayyor ulanishlar puli (Windows va sekin disklarda sezilarli); papka tekshiruvi bir marta; sahifa keshi 4 MB/ulanish.
- **Ustoz guruh ro'yxati** (vaqt, davomat, oxirgi natija) har o'quvchi uchun alohida emas, bitta SQL bilan hisoblanadi: 400 o'quvchida 300 ms → 13 ms.
- **Kesh:** kam o'zgaradigan ro'yxatlar (mavzular, imtihon profillari, biletlar, belgilar) brauzerda 30 soniya saqlanadi, har qanday yozuvdan keyin tozalanadi.
- **Yengil rejim:** kam xotirali (≤2 GB) / kam yadroli telefonlarda yoki «Trafik tejash» yoqilganda animatsiya, soya, glow va filtrlar avtomatik o'chadi (qo'lda: `localStorage.bam_lite = "1"`); uzun ro'yxatlarda ekrandan tashqari kartochkalar chizilmaydi.
- **Nginx:** JS/CSS to'g'ridan-to'g'ri Nginx'dan (Python'siz), versiyali fayllar 1 yil keshlanadi, gzip proxy javoblariga ham.
- Testlar: 184 ta.

## 1.1.1
- **Tuzatish:** yangi FastAPI versiyasida har bir so'rov `TypeError: get_logger() takes 1 positional argument…` bilan 500 xato berardi (FastAPI ichki telemetriyasi o'rnatilgan OpenTelemetry bilan mos kelmasdi). Ilova endi telemetriyani chetlab o'tadi — qaysi versiya o'rnatilgan bo'lsa ham ishlaydi.
- `bank_import`: savollar fayli topilmasa traceback o'rniga tushunarli xabar chiqadi.
- `run.bat`: har so'rovni yozuvchi access-log o'chirildi.

## 1.1.0
- **`data/` papkasi:** baza (`data/db/barkamol.db`) va barcha yuklangan fayllar (`data/media/`) loyiha ildizidagi alohida papkaga ajratildi (`backend/` va `frontend/` kabi). Kod yangilanganda tegilmaydi, zaxira va boshqa serverga ko'chirish osonlashdi, GitHub'ga tushmaydi (`.gitignore`). Eski `backend/data/` birinchi ishga tushishda avtomatik ko'chiriladi; eski server (`/var/lib/barkamol`) `update.sh` orqali o'zi ko'chadi. Serverda: `/opt/barkamol/data` (`BAM_DATA_DIR`).
- Yangi skriptlar: `barkamol-export` (data/ → bitta arxiv), `barkamol-import` (arxivni tiklash); `backup.sh` data/backups ga yozadi.
- **Atamalar:** interfeysda Developer → «Dasturchi», Founder → «Boshqaruvchi».
- **Ustoz:** guruhning eng ko'p xato savollari bosiladi (to'g'ri javob, izoh, kim xato qilgani); «Test yechish» — ustoz o'quvchilar bilan birga mashq qiladi (guruh/o'quvchi xatolari, bilet, tasodifiy bazadan; natija saqlanmaydi, reyting va medalga ta'sir qilmaydi); o'quvchi profilida va guruh ro'yxatida test ishlashga sarflangan jami vaqt (jami / 7 kun / 30 kun; yakunlangan urinishlar va Battle).
- Testlar: 181 ta.

## 1.0.0 — yakuniy (deploy uchun tayyor)
- **DEPLOY.md** — Linux serverga to'liq deploy qo'llanmasi (DNS, o'rnatish, HTTPS, yangilash, zaxira, tiklash, muammolar).
- **install.sh** endi Nginx va HTTPS'ni (Let's Encrypt) ham o'zi sozlaydi; HTTPS bo'lmasa cookie `Secure` avtomatik o'chiriladi (kirish buzilmasligi uchun).
- **Tezlik:** JS/CSS `?v=versiya` bilan 1 yil keshlanadi (landing ham), sahifalar xotirada, Nginx gzip, SQLite keshi/mmap/temp_store; favicon keshi.
- **Jurnallar:** uvicorn access-log o'chirilgan (`--no-access-log --log-level warning`), Nginx faqat xatolarni yozadi.
- **Xavfsizlik:** systemd `NoNewPrivileges`, `PrivateTmp`, `ProtectSystem`.
- **Interfeys matni:** diniy ohangdagi so'zlar olib tashlandi («Ilohiy» darajasi → «GOAT», «barakalla» → boshqa), ko'proq Gen-Z ohangi (bo'sh holatlar, maqsad xabarlari, medal bildirishnomasi).

## 1.0.0-rc14
- **O'quvchi profillari, do'stlar va medallar.**
  - **Profil:** guruh, umumiy statistika (ball, o'rin, testlar, to'g'ri javoblar, o'rtacha natija, ketma-ket kunlar, Battle g'alabalari, do'stlar), so'nggi yutuqlar va medallar. Boshqa o'quvchilar profilingizni ko'ra oladi, lekin **login (username) va telefon hech qachon ko'rinmaydi**. Tug'ilgan kun faqat siz «Maxfiylik» bo'limida ruxsat bersangiz ko'rinadi.
  - **Qidiruv:** faqat ism/familiya bo'yicha (login bo'yicha topilmaydi), natijadan profilga o'tish.
  - **Do'stlar:** so'rov yuborish, qabul qilish, rad etish, bekor qilish, do'stlikni o'chirish; do'stlar ro'yxati va ularning profili. So'rov va yangi medal haqida bildirishnoma; menyuda so'rovlar soni.
  - **14 ta medal, 1–8+ darajalar:** Mukammal javob, Xatolar ustasi, Bilimdon, Tinimsiz mashq, Tezkor bilimdon, Mavzu mutaxassisi, Imtihon chempioni, Battle chempioni, Do'stona, Faol o'quvchi, Mukammallik sari, Bilim ovchisi, Qayta urinish, Top-10. Daraja oshgan sari ko'rinish kuchayadi (rang, nur, 9+ da toj). Olinmagan medal qulf bilan; bosilsa — shart, joriy natija, keyingi darajagacha qolgani va daraja tarixi.
  - **Avtomatik berish:** barcha shartlar serverda tekshiriladi (test, imtihon, Battle yakunida), medal xatosi asosiy jarayonni buzmaydi. Oldingi darajalar tarixda saqlanadi.
  - **Developer → «Medallar»:** har medal uchun daraja chegaralari, parametrlar, yoqish/o'chirish, standartga qaytarish, hammani qayta hisoblash.
  - Yangi jadvallar: `medal_config`, `student_medals`, `medal_events`, `medal_init`, `friendships`; `students.show_birth_date`.
- Testlar: 173 ta (yangi 25 ta).

## 1.0.0-rc13
- **Student Battle (ko'p ishtirokchili viktorina)** — menyuda «Battle», bosh sahifada ⚔️ tugmasi.
  - **Yaratish:** har qanday o'quvchi: nom, test turi (savollar bazasi: barcha yoki tanlangan mavzular / tayyor ochiq test), savollar soni (5, 10, 15, 20, 30, 40), vaqtli yoki vaqtsiz, o'yin rejimi — **Accuracy** (kim ko'proq to'g'ri javob bersa) yoki **Kahoot** (to'g'ri javob + tezlik: 500–1000 ball), maksimal ishtirokchilar.
  - **Lobby:** ochiq lobbilar hammaning Battle sahifasida; sozlamalar, yaratuvchi profili va ishtirokchilar; faqat yaratuvchi boshlaydi (kamida 2 ishtirokchi bilan); boshlangach yangi kishi qo'shila olmaydi; 5 soniyalik sanoq hammaga bir vaqtda.
  - **O'yin:** hamma bir xil savollarni bir xil tartibda (variantlar ham) oladi; savol, ball va javob vaqti serverda; har savolga bir marta javob; vaqtli rejimda umumiy taymer (har savolga 30 soniya), vaqtsizda taymer yo'q. To'g'ri javob klientga faqat javob berilgandan keyin (faqat o'ziga) yuboriladi.
  - **Natijalarni yashirish:** tugatgan o'quvchining natijasi darhol saqlanadi, lekin reyting va natijalar hamma tugatmaguncha **hech kimga** (o'ziga ham) ko'rsatilmaydi (server 409 qaytaradi). Tugatgan o'quvchi «Battle davom etmoqda. Boshqa ishtirokchilar yakunlashini kuting» xabarini ko'radi va sahifadan chiqib ketishi mumkin; hamma tugagach Battle o'zi yakunlanadi va bildirishnoma keladi. Vaqt tugasa qolgan javoblar avtomatik yakunlanadi.
  - **Nofaollik:** o'yinda 2 daqiqa signal bermagan YOKI sahifa ochiq turib 2 daqiqa birorta savolga javob bermagan o'quvchi avtomatik yakunlanadi (natijasi shu paygacha saqlanadi). Yaratuvchi nofaol bo'lsa Battle hamma uchun tugatiladi; lobbyda nofaol yaratuvchi bo'lsa Battle bekor qilinadi, nofaol ishtirokchi chiqariladi. Fon vazifasi har 30 soniyada tekshiradi.
  - **Natijalar sahifasi (Kahoot uslubi):** 1–2–3-o'rinlar uchun podium va fon, to'liq reyting jadvali, to'g'ri/noto'g'ri soni, ball, sarflangan vaqt, yakuniy o'rin.
  - **Battle tarixi:** profilda va alohida sahifada oxirgi 20 ta Battle (nom, sana, ishtirokchilar, o'rin, to'g'ri javoblar, ball, rejim); bosilsa batafsil natijalar.
  - **Ishonchlilik:** internet uzilsa javob telefonda saqlanadi va aloqa tiklangach qayta yuboriladi (ikki marta hisoblanmaydi); sahifa yangilansa savol va taymer qayta boshlanmaydi; bir o'quvchi bir vaqtda faqat bitta faol Battle'da (bazadagi UNIQUE indeks bilan).
  - Yangi jadvallar: `battles`, `battle_participants`, `battle_questions`, `battle_answers`, `battle_results`. Battle'da ishlatilgan savol/test Developer tomonidan butunlay o'chirilmaydi (tarix saqlanadi).
- Testlar: 148 ta (Battle bo'yicha 31 ta).

## 1.0.0-rc12
- **Imtihon profillari qayta ishlandi:** nashr qilish uchun nom/sana/rasmiy manba yozish talabi olib tashlandi — **bir bosishda** «Nashr qilish», «Yashirish», «Arxivlash», «Arxivdan chiqarish», «O'chirish» (imtihon topshirilgan profil o'chirilmaydi, arxivlanadi). Yangi: tahrirlash (qoidalar o'zgarsa versiya oshadi, eski natijalar saqlanadi), nusxa olish, tayyor shablonlar (20/10/50 savol), mavzular bo'yicha savol taqsimoti, holat filtrlari, har profil statistikasi (urinishlar, o'tish %, o'rtacha natija), «Savollar yetarlimi?» tekshiruvi, mobilga mos kartochkalar.
- **O'quvchi interfeysi:** bosh sahifada daraja (1–10) va keyingi darajagacha progress, ketma-ket kunlar 🔥, kunlik maqsad (20 savol), rangli tezkor tugmalar, imtihondan o'tganda tantana animatsiyasi.
- **Mobil ko'rinish ixchamlashtirildi** (oddiy telefon ekrani 360–414 px): kichikroq matn, ikonka va tugmalar, zichroq kartochkalar.
- Xato tuzatildi: yangi kodda `pct` nomi takrorlanib, Founder sahifalarini buzishi mumkin edi (sinovda topilib tuzatildi).

## 1.0.0-rc11
- Yangilashdan keyin brauzer eski sahifa/JS/CSS fayllarini ko'rsatib qolmasligi uchun: statik fayllar `Cache-Control: no-cache` (har safar tekshiriladi) va `/app` sahifasida fayl manzillariga `?v=<versiya>` qo'shiladi.

## 1.0.0-rc10
- **Yordam bo'limi** (menyuda): administratorning Telegram tugmasi, yordam matni (matn, **havola**, rasm, video, PDF — blok muharriri), «Platforma haqida» matni, platforma versiyasi va yangilanishlar tarixi. **Tahrirlash faqat Developer akkauntiga** ruxsat etilgan (server ham tekshiradi); qolganlar faqat o'qiydi.
- Blok muharririga yangi **«Havola»** bloki (dars/materiallarda ham ishlaydi; faqat https://, tel:, mailto: qabul qilinadi).
- **Popup xabarlar** (Founder/Developer menyusi: «Popup xabarlar»): sarlavha, matn, rasm, tugma-havola; kimlarga ko'rsatilishi (o'quvchi / ustoz / Founder); **bir akkauntga faqat bir marta** yoki **platformaga har safar kirganda**; muddat (sanadan–sanagacha); faol/o'chirilgan; «Qayta ko'rsatish»; necha kishi ko'rgani.
- **Serverda oson yangilash** (`deploy/`): `install.sh` (birinchi o'rnatish), `update.sh` (yangi zip → bir buyruq), `rollback.sh`. Baza (`/var/lib/barkamol`) va sozlamalar (`/etc/barkamol.env`) kod papkasidan tashqarida, yangilashda tegilmaydi. update.sh: zip tekshiradi → bazani zaxiralaydi → yangi kodni bazaning NUSXASIDA sinaydi → almashtiradi → sog'liqni tekshiradi → muammo bo'lsa **avtomatik eski versiyaga qaytadi**. Baza fayli bor zip rad etiladi.

## 1.0.0-rc9
- **Moliya bo'limi Founder uchun qayta ishlandi** (oddiy o'zbek tilida, katta yozuv va tugmalar):
  - Tepada ikkita katta tugma: **To'lov qabul qilish** (o'quvchini ism bilan toping → summani yozing → usulni tanlang → saqlang) va **Xarajat yozish** (tayyor toifa tugmalari: Ijara, Maosh, Yoqilg'i…).
  - **Umumiy ko'rinish:** bugun / hafta / oy / yil kirgan va sarflangan pul, oylik foyda yoki zarar, qarzdorlik (30 kundan ortiq to'lamaganlar alohida), oxirgi 6 oy diagrammasi, xarajatlar toifalar bo'yicha, oxirgi to'lovlar.
  - **Qarzdorlar:** telefon (bosib qo'ng'iroq qilish), oxirgi to'lov sanasi, eng uzoq to'lamaganlar yuqorida.
  - **Kirgan to'lovlar:** davr tugmalari (bugun, hafta, oy…), qidiruv, jami summa.
  - **Kvitansiya:** har to'lov uchun chop etiladigan kvitansiya.
  - Yangi: shartnoma chegirmasini o'zgartirish (sabab bilan), xato xarajatni o'chirish (jurnalda saqlanadi), to'lovlar va xarajatlarni Excel (CSV) ga yuklash, filial bo'yicha filtr.
  - Summa kiritishda bo'shliq bilan yozish mumkin va pastda o'qilishi ko'rinadi.
- «Bilet rasmlari» menyudan olib tashlandi (sahifa `/f/ticket-images` manzili orqali ishlaydi).

## 1.0.0-rc8
- **2026 yil biletlari bazaga yuklandi:** 139 ta bilet («1-bilet» … «139-bilet», tartib bo'yicha), 1351 ta savol — har biri o'z raqami va tartibi bilan, har birida 2–7 variant va bitta to'g'ri javob. Yuklash: `setup.bat` o'zi bajaradi yoki `python -m app.bank_import`, yoki Founder/Developer panelidagi **Bilet rasmlari → «Biletlarni bazaga yuklash»** (qayta bosish xavfsiz). Manba: `backend/data_src/avtotest_2026.txt`.
- Manba faylda 32 ta savol umuman yo'q yoki buzilgan (masalan 85-bilet 6–10) — ular qo'shilmadi; ro'yxat yuklash hisobotida chiqadi.
- **Rasmlar:** matn faylda rasmlar yo'q. Rasmga tayanadigan savollar (taxminan 600 ta) `rasm kutmoqda` deb belgilangan: ular biletda turadi (o'quvchiga «rasm hali yuklanmagan» deb ko'rsatiladi), lekin simulyator, marafon va mashqning tasodifiy tanlovlariga rasm biriktirilmaguncha tushmaydi. Rasm biriktirish: **Bilet rasmlari** sahifasida fayllarni «bilet-savol.jpg» nomi bilan (masalan `12-5.jpg`) bir yo'la tanlang, yoki `python -m app.bank_import --images PAPKA`. GIF va video ham mumkin.

## 1.0.0-rc7
- **Raqamli ro'yxat istalgan raqamdan boshlanadi:** «83.» ko'rinishidagi matn paste qilinsa ro'yxat 83, 84, 85… bo'lib davom etadi; yangi blokda `7. ` yozilsa 7 dan boshlanadi; raqamni bosish yoki «⋮⋮ → Raqamdan boshlash…» bilan o'zgartirish mumkin. O'quvchi ko'rinishida ham shu raqamlar saqlanadi.
- **Darsning mini-testi dars yaratish oynasida:** darsning oxirida savollar yoziladi (2–7 variant, bitta to'g'ri javob, rasm/GIF/video bilan, tartibini o'zgartirish mumkin). Dars nashr qilinganda mini-test «Testlar» bo'limida ham alohida test bo'lib chiqadi va alohida yechiladi; dars ichidan ham «Mini-testni boshlash» ishlaydi. Dars sarlavhasi o'zgarsa test nomi ham yangilanadi, mini-test savollari tahrirlansa test ham yangilanadi.

## 1.0.0-rc6
- **Imtihon simulyatori** (Biletlar bo'limi): bazadan tasodifiy 20 savol, 25 daqiqa, 18 ta to'g'ri javob bilan «O'tdi», aks holda «Yiqildi».
- **Barcha test va imtihonlarda yagona qoidalar:** doimiy yuqori panel (taymer, «7/20», progress bar); har savolga BIR marta javob — to'g'ri/noto'g'riligi izoh bilan darhol ko'rinadi, javobni o'zgartirib yoki olib tashlab bo'lmaydi; «Keyingi» tugmasi bilan o'tiladi; vaqt tugasa test o'zi yakunlanadi. Natijada to'g'ri/noto'g'ri soni, foiz va O'tdi/Yiqildi. Vaqt — savol boshiga 75 soniya (20 savol = 25 daqiqa), o'tish — 90% (ustoz/imtihon profilida o'zi belgilagan vaqt va chegara saqlanadi).
- **Savollar:** 2–7 ta variant, aynan bitta to'g'ri javob (muharrirda radio tugma). Eski ko'p javobli savollar o'qishda ishlayveradi, lekin yangisini yaratib bo'lmaydi.
- **Ball tizimi qayta qurildi:** ball faqat tugatilgan va kamida 50% to'g'ri yechilgan testda, har bir to'g'ri javobga +1 (xatolar ustida ishlash ham; bir savol bir kunda 1 marta). Boshlash, tashlab ketish, 50% dan past natija — ball yo'q. Bonus: kuniga 100 ballga yetsa +10, 200 dan oshsa +30, umrbod 600 ballga yetsa +50 (bir marta). Eski «o'zlashtirish/kunlik/yakun/topshirish» ballari olib tashlandi.

## 1.0.0-rc5
- **Notion uslubidagi blok muharriri** (dars va materiallar): ketma-ket bloklar — matn, sarlavha 1–3, ro'yxat, raqamli ro'yxat, vazifa (✓), iqtibos, izoh qutisi, yig'iladigan blok, ajratgich, kod, rasm/GIF, video, PDF.
  - «/» bosilsa blok turlari menyusi (yozib qidiriladi, strelka/Enter); markdown yorliqlari (`# `, `## `, `- `, `1. `, `[] `, `> `, `---`).
  - Enter — yangi blok (ro'yxat davom etadi, bo'sh element oddiy matnga aylanadi), Backspace — oldingi blok bilan birlashtirish/turini qaytarish, strelkalar bloklar orasida yuradi.
  - Har blok yonida «+» va «⋮⋮»: turini almashtirish, nusxa, yuqoriga/pastga, o'chirish; «⋮⋮» ni sudrab tartiblash ham mumkin.
  - Matnni belgilasangiz suzuvchi panel chiqadi: qalin, kursiv, tagiga chizish, rang, o'lcham, tozalash.
  - Rasm/GIF/video/PDF: Ctrl+V, sudrab tashlash yoki tugma bilan; yuklanayotganda blok ko'rinadi, har biriga izoh yoziladi. Ko'p qatorli matn paste qilinsa bloklarga bo'linadi.
  - Pastda tezkor tugmalar paneli (telefon uchun qulay).
  - Eski (oddiy/boy matn + biriktirilgan fayllar) darslar tahrirlanganda avtomatik bloklarga aylantiriladi; o'quvchi yangi darslarni blok ko'rinishida ko'radi.
  - Xavfsizlik: blok matni serverda yana tozalanadi (faqat qalin/kursiv/tagiga chizilgan/rang/o'lcham), media bloki mavjud va mos turdagi fayl bo'lishi shart, ko'pi bilan 300 blok.

## 1.0.0-rc4
- **Profil bo'limi**: menyudagi ism-familiya (rasm bilan) bosilsa ochiladi; shaxsiy ma'lumotlar faqat o'qish uchun (o'zgartirish faqat Founder/Developer'da, «Foydalanuvchilar» orqali). Profil rasmini hamma yuklaydi, yangilaydi va o'chiradi (JPG/PNG/WebP, 2 MB). Rasm reytingda ism yonida ko'rinadi.
- **Ball ishlash qiyinlashtirildi**: to'g'ri javob +1 (kuniga 30 gacha, bir savol 7 kunda 1 marta), xatoni tozalash +4, kunlik faollik +3 (10 ta ball berilgan to'g'ri javobdan keyin), test yakuni +3, topshirish +10, 100% natija +8.
- **Reyting «Hammasi»**: umumiy ball faollikka bog'liq — 2 kun kechiriladi, keyin har kuni ~3% (kamida 3 ball) kamayadi, o'rin ham pasayadi. **«Shu hafta»**: har dushanba 0 dan boshlanadi va umumiy ballga ta'sir qilmaydi.
- **Reyting dizayni**: 4–10 o'rin alohida fon, 3-o'rin bronza, 2-o'rin yaltiroq kumush animatsiya, 1-o'rin kattalashtirilgan va eng jonli oltin animatsiya. Faolsiz o'quvchida «💤 N kun» belgisi.

- Tuzatishlar: tungi rejimda o'z qatoringiz va 1–3 o'rinlarda matn ko'rinmasligi; telefonda 1-o'rin qatori ixchamlashtirildi (rasm kichraytirildi); 1-o'ringa yangi effektlar (uchib chiqadigan yulduzchalar, pulsatsiyalanuvchi halqa, yaltirovchi ism); sahifa ochilganda atrofida oq to'rtburchak chiqishi (fokus halqasi) olib tashlandi.
- Hali ball ishlamagan o'quvchi reytingda ko'rsatilmaydi (haftalikda — shu hafta ball olmagan; «Hammasi»da — umuman ball ishlamagan).

- Sayt belgisi (favicon): yashil rulli logotip — brauzer sahifasi, kabinet va 404 uchun (SVG, PNG, ICO, iPhone belgisi). Bosh sahifaga yengil animatsiyalar: bo'limlar silliq paydo bo'ladi, kartalar ustiga olib borilsa biroz ko'tariladi, hero'dagi yo'l chiziqlari sekin yiltillaydi.

- Tuzatish: sayt belgisi (favicon) va iPhone «Bosh ekranga qo'shish» belgisi. Oldingi PNG/ICO fayllar buzuq yaratilgan edi; endi 32/180/192/512 px yashil rul belgisi (shaffofliksiz), `manifest.webmanifest` va iOS meta teglari qo'shildi.

## 1.0.0-rc3
- **Bosh sahifa** (`/`) — Barkamol avtomaktab landing sahifasi (birinchi kirishda 1,5 soniyalik yuklanish animatsiyasi). Shaxsiy kabinet va platforma tugmalari `/app` (kirish sahifasi)ga olib boradi; kirish sahifasida «Hali akkauntingiz yo'qmi?» tugmasi bosh sahifadagi Aloqa bo'limiga qaytaradi. Chiroyli 404 sahifa.
- **Mobil**: 3 chiziqli ochiladigan menyu (bildirishnoma | rejim ikonkalari yuqorida, «Akkauntdan chiqish» menyuda), kun/tun rejimi ikonka bilan, mobilga moslangan tugma va jadvallar.
- **Test paytida** yuqori panel va menyu yashirinadi; taymer ko'rinadi va ishlaydi.
- **Reyting va ball (XP)**: to'g'ri javob, xatoni tozalash, kunlik faollik, test yakuni va topshirish uchun ball; o'quvchi guruh / filial / umumiy top-50 ni ko'radi (boshqa o'quvchilarning familiyasi qisqartirilgan). Founder/Developer va ustoz ham reytingni ko'radi.
- **Filial, kurs, guruh** o'chirilsa savatga tushadi (faol o'quvchi/ichki element bo'lsa o'chirilmaydi); tiklash mumkin.
- **Xatolarim**: «Faol / O'zlashtirilgan» tugmalari olib tashlandi, faqat qolgan xatolar ko'rinadi va ular ustida ishlanadi.
- **Ustoz**: guruh bo'yicha xatolar va reyting, o'quvchi sahifasida xatolari, davomati, ball va mavzu ko'rsatkichlari.
- **Dars va materiallarda boy matn**: qalin, kursiv, tagiga chizilgan, rang, o'lcham, Sarlavha 1/2/3, ro'yxat (server tozalaydi). Rasm/GIF/video/PDF ni Ctrl+V, sudrab tashlash yoki tanlash bilan qo'shish.
- Tuzatish: savol ostida «null» matni chiqishi.

## 1.0.0-rc2
- **Developer roli:** hamma turdagi akkauntlarni (Founder, Developer ham) yaratish, bloklash, o'chirish/tiklash, parol tayinlash, sessiyani tugatish. Founder faqat ustoz va o'quvchilarni boshqaradi.
- **Savat:** o'chirilgan savol/test/dars/material/bilet/belgi savatga tushadi; tiklash — ustoz (o'zinikini)/Founder/Developer; butunlay o'chirish va savatni tozalash — faqat Developer.
- **Parol siyosati:** parolni Founder/Developer tayinlaydi, birinchi kirishda almashtirish so'ralmaydi; esdan chiqsa qayta tayinlanadi.
- **Sessiya siyosati:** yangi kirish eski sessiyani tugatadi (eski qurilma sababini ko'radi); bir vaqtda bitta sessiya saqlanadi.
- Eski bazalar avtomatik yangilanadi (rol cheklovi). Mavjud o'rnatishda bir marta: `python -m app.manage create-developer --username dev --password ...`
- `manage check` Developer akkauntini tekshiradi.

## 1.0.0-rc1
- Media: rasm, GIF, video, PDF — savol, dars, material, e'lon va ustoz xabarlarida.
- Materiallar bo'limi (tasdiqlash jarayoni bilan).
- References v2: biletlar, xatolar ro'yxati, marafon, kunlik o'rganish, maqsad/streak, mavzu tahlili, yo'l belgilari kutubxonasi, dars mini-testi, savol sifati maydonlari.
- `python -m app.manage check` (ishga tushirishdan oldingi tekshiruv), `media-gc` (ishlatilmagan fayllar), `scripts/loadtest.py` (yuklama sinovi).
- Mobil ko'rinishdagi yon siljish tuzatildi.

## 0.1.0
- Birinchi ishchi versiya: akkauntlar, bitta faol sessiya, mashq/imtihon, ustoz va Founder panellari, moliya, audit.
