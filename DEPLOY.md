# Barkamol Avto Maktab — Linux serverga to'liq deploy

Ubuntu 22.04/24.04 yoki Debian 12 uchun. Kerak: server (1 vCPU / 1 GB RAM yetadi), domen, root (sudo) kirish.

## 1. Tayyorgarlik
1. Domen A-yozuvini server IP manziliga qarating (`avto.example.uz → 203.0.113.10`). DNS yangilanishi bir necha daqiqa olishi mumkin.
2. Serverga kiring: `ssh root@SERVER_IP`
3. Xavfsizlik devori (ixtiyoriy, tavsiya):
   ```bash
   ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
   ```

## 2. Zipni serverga yuklash
Kompyuteringizdan:
```bash
scp barkamol.zip root@SERVER_IP:/root/
```

## 3. Bir buyruq bilan o'rnatish
```bash
ssh root@SERVER_IP
cd /root && unzip -q barkamol.zip && sudo bash barkamol/deploy/install.sh /root/barkamol.zip
```
Skript so'raydi va o'zi bajaradi:
- Python, Nginx, SQLite, Certbot paketlarini o'rnatadi; `barkamol` tizim foydalanuvchisini yaratadi;
- kodni `/opt/barkamol/releases/...` ga qo'yadi, `venv` yaratadi, kutubxonalarni o'rnatadi;
- **Founder va Developer loginlari/parollarini** so'raydi (kamida 8 belgi), bazani yaratadi, 2026 savollar bankini yuklaydi;
- `systemd` xizmatini (`barkamol`) yoqadi — server qayta yonsa o'zi ishga tushadi;
- **domen**ni so'raydi, Nginx'ni sozlaydi (siqish, kesh, 60 MB gacha fayl);
- «HTTPS yoqilsinmi?» ga `y` desangiz Let's Encrypt sertifikati olinadi va avtomatik yangilanadi;
- har kuni 03:00 da zaxira nusxa (30 kun saqlanadi).

Domenni oldindan berish: `BAM_DOMAIN=avto.example.uz sudo -E bash barkamol/deploy/install.sh /root/barkamol.zip`

## 4. Tekshirish
```bash
curl -s http://127.0.0.1:8000/api/v1/health     # {"status":"ok",...,"version":"1.0.0"}
systemctl status barkamol --no-pager
```
Brauzerda `https://avto.example.uz` — landing, `https://avto.example.uz/app` — kabinet. Founder login bilan kiring va parolni almashtiring.

## 5. Yangilash (baza va media saqlanadi)
```bash
scp barkamol.zip root@SERVER_IP:/root/
sudo bash /opt/barkamol/current/deploy/update.sh /root/barkamol.zip
```
Skript: zipni tekshiradi → bazadan zaxira oladi (`/opt/barkamol/data/backups/pre-update-*.db`) → yangi kodni baza nusxasida sinaydi → almashtiradi → sog'liqni tekshiradi. Muammo bo'lsa o'zi eski versiyaga qaytadi. Qo'lda qaytarish: `sudo bash /opt/barkamol/current/deploy/rollback.sh`.

## 6. HTTPS'ni keyinroq yoqish
O'rnatishda o'tkazib yuborgan bo'lsangiz:
```bash
certbot --nginx -d avto.example.uz --redirect
sed -i 's/^BAM_COOKIE_SECURE=.*/BAM_COOKIE_SECURE=1/' /etc/barkamol.env && systemctl restart barkamol
```
> Eslatma: `BAM_COOKIE_SECURE=1` faqat HTTPS bilan ishlaydi; HTTP'da bo'lsa `0` bo'lishi shart, aks holda tizimga kirib bo'lmaydi.

Sertifikat yangilanishini sinash: `certbot renew --dry-run`.

## 7. Papkalar va sozlamalar
| Joy | Nima |
|---|---|
| `/opt/barkamol/current` | joriy kod (symlink), `/opt/barkamol/releases/` — oxirgi 5 versiya |
| `/opt/barkamol/data/db/barkamol.db` | baza (SQLite, WAL) |
| `/opt/barkamol/data/media` | foydalanuvchilar yuklagan rasm/video/PDF |
| `/etc/barkamol.env` | sozlamalar (yangilashda tegilmaydi) |
| `/opt/barkamol/data/backups` | zaxira nusxalar |
| `/etc/nginx/sites-available/barkamol` | Nginx sozlamasi |

`/etc/barkamol.env` o'zgargach: `systemctl restart barkamol`.

## 8. Foydali buyruqlar
```bash
journalctl -u barkamol -n 50 --no-pager        # faqat ogohlantirish va xatolar (access-log o'chirilgan)
systemctl restart barkamol                      # qayta ishga tushirish
cd /opt/barkamol/current/backend && sudo -u barkamol env $(grep -v '^#' /etc/barkamol.env | xargs) /opt/barkamol/venv/bin/python -m app.manage --help   # foydalanuvchi/parol boshqaruvi
barkamol-backup                                 # zaxirani hozir olish
```
Zaxiradan tiklash: `systemctl stop barkamol && cp /opt/barkamol/data/backups/db/barkamol-YYYY-MM-DD.db /opt/barkamol/data/db/barkamol.db && chown barkamol:barkamol /opt/barkamol/data/db/barkamol.db && systemctl start barkamol`

## 8.1. `data/` papkasi — zaxira va boshqa serverga ko'chirish
Saytning BARCHA o'zgaruvchan ma'lumoti bitta papkada: **`/opt/barkamol/data/`** (`db/`, `media/`, `backups/`). Kod (`/opt/barkamol/releases/...`) alohida, shuning uchun skript yoki qo'lda kodni almashtirganda baza va fayllarga hech narsa bo'lmaydi.
- **To'liq zaxira/ko'chirish arxivi:** `sudo barkamol-export` → `/root/barkamol-data-SANA.tar.gz` (sayt ishlab turganda ham izchil nusxa).
- **Yangi serverda:** avval `install.sh` (yangi o'rnatish), keyin `scp` bilan arxivni ko'chiring va `sudo barkamol-import /root/barkamol-data-SANA.tar.gz`. Eski ma'lumot o'chirilmaydi, `data/backups/before-import-*` ga olib qo'yiladi.
- **Qo'lda:** `rsync -a /opt/barkamol/data/ YANGI_SERVER:/opt/barkamol/data/` (xizmatni to'xtatib: `systemctl stop barkamol`).
- Eski o'rnatishda (`/var/lib/barkamol`) bo'lsa, `update.sh` ma'lumotni birinchi yangilashda **o'zi** `data/` ga ko'chiradi.
- Boshqa joyga qo'yish: `/etc/barkamol.env` ichida `BAM_DATA_DIR=/mnt/disk/barkamol-data`.

## 8.2. GitHub
`data/` papkasi `.gitignore`da (faqat `.gitkeep` va `README.txt` qoladi): baza va foydalanuvchi fayllari repoga tushmaydi. Kodni GitHub'dan olib serverga qo'yish: `git archive --prefix=barkamol/ -o barkamol.zip HEAD` → `update.sh`.

## 9. Tezlik va yengillik (nimalar sozlangan)
- Nginx: JS/CSS ni o'zi beradi (1 yil kesh, versiya bilan), gzip siqish, jurnal faqat xatolarni yozadi, proxy keep-alive.
- Ilova: JS/CSS fayllar versiya bilan chaqiriladi va 1 yil keshlanadi (yangilanganda avtomatik yangilanadi); sahifalar xotirada saqlanadi.
- SQLite: WAL, 16 MB kesh, mmap, xotirada vaqtinchalik jadvallar; barcha qidiruvlar indekslangan.
- Uvicorn: 1 jarayon, access-log o'chirilgan, `--log-level warning`. Bu maktab hajmi (yuzlab o'quvchi) uchun ortig'i bilan yetadi va Battle fon vazifasi takrorlanmaydi. Ko'p `--workers` qo'ymang.
- Rasm/video: brauzerda 1 kun keshlanadi.

## 10. Muammolar
| Alomat | Yechim |
|---|---|
| Login qilganda «sessiya» xatosi | HTTP'da `BAM_COOKIE_SECURE=1` turibdi → `0` qiling yoki HTTPS yoqing |
| 502 Bad Gateway | `systemctl status barkamol`, `journalctl -u barkamol -n 50` |
| Video yuklanmaydi | Nginx `client_max_body_size 60m` (sozlangan); tarmoq tezligini tekshiring |
| Certbot xatosi | DNS A-yozuvi serverga qaraganini va 80-port ochiqligini tekshiring |
