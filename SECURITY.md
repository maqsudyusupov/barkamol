# Xavfsizlik (OWASP ASVS / Top 10 bo'yicha)

Asosiy tamoyil: **tezlik birinchi**. Barcha himoya RAMda, indeksli bitta so'rov yoki bir necha mikrosekundli tekshiruv bilan ishlaydi; og'ir middleware yo'q.

## Qatlamlar
| Xavf | Himoya | Joyi |
|---|---|---|
| SQL injection | Faqat parametrli so'rovlar; dinamik qismlar (jadval/ustun) ichki oq ro'yxatdan | `services/*` |
| XSS | Server tozalovchisi (teg/atribut oq ro'yxati, `style`/`on*` yo'q) + qat'iy CSP (`script-src 'self'`, inline yo'q) + klient `h()` xavfli `javascript:`/`data:` havolalarni qo'ymaydi | `services/richtext.py`, `guard.py`, `js/core.js` |
| CSRF | Sessiyaga bog'liq token (doimiy vaqtda solishtiriladi) + `SameSite=Lax` + Origin tekshiruvi | `deps.py`, `guard.py` |
| Clickjacking | `X-Frame-Options: DENY`, `frame-ancestors 'none'` | `guard.py` |
| Brute-force | Uch qatlam: login+IP (5), login jami (20), IP jami (100) / 15 daqiqa; begona IP boshqani bloklay olmaydi; xato javoblari bir xil, vaqt tenglashtirilgan | `services/auth.py` |
| Parol | Argon2id (m=19 MiB, t=2, p=1, OWASP), bir vaqtda 3 ta hisoblash chegarasi, eski hash kirishda yangilanadi | `security.py` |
| Sessiya | 256-bit token, bazada faqat SHA-256; HttpOnly, SameSite, HTTPS'da avtomatik `Secure`; bitta faol sessiya; idle/absolyut muddat; majburiy chiqarish | `services/auth.py` |
| Rate limit | Ilova: sessiya bo'yicha 600/daq (yozish 240), login 20, yuklash 30, IP bo'yicha 3000. Nginx: 40 r/s, login 30 r/daq | `guard.py`, `deploy/nginx.conf` |
| DoS (hajm) | JSON 1 MB, yuklash 50 MB (turga qarab 5–50), nginx timeout'lari (slowloris), `limit_conn` | `guard.py`, nginx |
| Fayl yuklash | Faqat Boshqaruvchi/Ustoz; tur fayl **mazmunidan** (magic bytes); SVG/HTML yo'q; kengaytma/MIME oq ro'yxati; tur bo'yicha hajm; nom sha256; veb-ildizdan tashqarida; oqim bilan (RAMga to'liq o'qilmaydi); yuklab berishda `nosniff` + sandbox CSP | `routers/media.py`, `services/media.py` |
| Path traversal | Diskdagi yo'l faqat bazadagi hash nomidan; foydalanuvchi nomi faqat ko'rsatish uchun va tozalanadi | `services/media.py` |
| Avtorizatsiya / IDOR | Har endpointda rol (`require_role`), servislar `actor_id` bilan egalikni tekshiradi (o'quvchi — o'zinikini, ustoz — o'z guruhini) | `deps.py`, `services/*` |
| SSRF / RCE / deserializatsiya | Ilova tashqi URL'ga so'rov yubormaydi; `eval/exec/pickle/subprocess/yaml.load` ishlatilmaydi | audit |
| Ma'lumot oshkorligi | Umumiy xato matni (stack/SQL ko'rsatilmaydi), API hujjati standart yopiq, `Server` sarlavhasi yo'q, parol/token loglanmaydi | `main.py`, `guard.py` |
| Konfiguratsiya | `/etc/barkamol.env` 640, ma'lumot papkasi 700/600, `UMask=0077`, systemd sandbox (`NoNewPrivileges`, `CapabilityBoundingSet=` bo'sh va h.k.) | `deploy/` |
| Tozalash | Eski login urinishlari (1 kun) va tugagan sessiyalar (7 kun) soatiga bir marta o'chiriladi | `services/maintenance.py` |

## Sozlash (ixtiyoriy, `/etc/barkamol.env`)
`BAM_RATE_API`, `BAM_RATE_WRITE`, `BAM_RATE_LOGIN`, `BAM_RATE_UPLOAD`, `BAM_MAX_FAILED_LOGINS`, `BAM_MAX_JSON_BYTES`. Standart qiymatlar sinf/maktab Wi-Fi (bitta IP ortida ko'p o'quvchi) uchun yetarlicha keng.

## Muntazam tekshiruv
- Bog'liqliklar: serverda oyiga bir marta `/opt/barkamol/venv/bin/pip install pip-audit && /opt/barkamol/venv/bin/pip-audit -r /opt/barkamol/current/requirements.txt`.
- Tizim: `sudo apt update && sudo apt upgrade` (OpenSSL, nginx), `certbot renew --dry-run`.
- HTTPS yoqilganini tekshirish: `curl -sI https://DOMEN/app | grep -i strict-transport`.
- Zaxira: `deploy/backup.sh` (kunlik) va vaqti-vaqti bilan tiklab ko'rish.

## Ma'lum cheklovlar (ongli qarorlar)
- Rasmlar qayta kodlanmaydi (Pillow qo'shilmagan: qo'shimcha bog'liqlik va CPU). Fayllar mazmun bo'yicha tekshiriladi, faqat ishonchli rollar yuklaydi; xohlansa keyin qo'shiladi.
- JWT ishlatilmaydi (server tomonidagi sessiya — bekor qilish oson, imzo kaliti kerak emas).
- Ma'lumotlar bazasi SQLite (PostgreSQL ishlatilmaydi).
