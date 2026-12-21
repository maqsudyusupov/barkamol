#!/bin/bash
# BIRINCHI O'RNATISH (Ubuntu/Debian, root). Bir marta ishlatiladi:
#   sudo bash install.sh /yo'l/barkamol.zip
# Keyingi yangilanishlar uchun faqat update.sh ishlatiladi (baza va media saqlanadi).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Root sifatida ishga tushiring: sudo bash install.sh barkamol.zip"; exit 1; }
ZIP="${1:-}"; [ -f "$ZIP" ] || { echo "Foydalanish: sudo bash install.sh /yo'l/barkamol.zip"; exit 1; }
APP=/opt/barkamol; DATA=/opt/barkamol/data

apt-get update -qq && apt-get install -y -qq python3 python3-venv python3-pip unzip sqlite3 rsync nginx curl certbot python3-certbot-nginx >/dev/null
id barkamol >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin barkamol
mkdir -p "$APP/releases" "$DATA/db" "$DATA/media" "$DATA/backups"
REL="$APP/releases/$(date +%Y%m%d-%H%M%S)"; TMP="$(mktemp -d)"
unzip -q "$ZIP" -d "$TMP"; SRC="$TMP/barkamol"; [ -d "$SRC/backend" ] || SRC="$TMP"
[ -f "$SRC/backend/app/__init__.py" ] || { echo "XATO: zip ichida backend/app topilmadi."; exit 1; }
mkdir -p "$REL"; cp -a "$SRC/." "$REL/"; rm -rf "$TMP" "$REL/data"
ln -sfn "$REL" "$APP/current"

python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --upgrade pip
"$APP/venv/bin/pip" install -q -r "$REL/requirements.txt"
sha256sum "$REL/requirements.txt" | cut -d' ' -f1 > "$APP/.requirements.sha"

[ -f /etc/barkamol.env ] || install -m 640 -o root -g barkamol "$REL/deploy/barkamol.env.example" /etc/barkamol.env
install -m 644 "$REL/deploy/barkamol.service" /etc/systemd/system/barkamol.service
chown -R barkamol:barkamol "$DATA"; chmod 700 "$DATA"; find "$DATA" -type d -exec chmod 700 {} +; find "$DATA" -type f -exec chmod 600 {} +   # ma'lumot faqat xizmat egasiga ochiq
chown -R root:barkamol "$APP"; chmod -R g+rX "$APP"

if [ ! -f "$DATA/accounts/accounts.db" ] && [ ! -f "$DATA/db/barkamol.db" ]; then
  read -r -p "Founder login: " FU; read -r -s -p "Founder parol (kamida 8 belgi): " FP; echo
  read -r -p "Developer login (yordam sahifasini tahrirlaydi): " DU; read -r -s -p "Developer parol: " DP; echo
  (cd "$REL/backend" && sudo -u barkamol env $(grep -v '^#' /etc/barkamol.env | xargs) \
    BAM_FOUNDER_USERNAME="$FU" BAM_FOUNDER_PASSWORD="$FP" BAM_DEVELOPER_USERNAME="$DU" BAM_DEVELOPER_PASSWORD="$DP" \
    "$APP/venv/bin/python" -m app.seed)
fi

# kunlik zaxira
install -m 755 "$REL/deploy/backup.sh" /usr/local/bin/barkamol-backup
install -m 755 "$REL/deploy/export-data.sh" /usr/local/bin/barkamol-export
install -m 755 "$REL/deploy/import-data.sh" /usr/local/bin/barkamol-import
install -m 755 "$REL/deploy/restore.sh" /usr/local/bin/barkamol-restore
# zaxira arxivi shifrlanadi: parol avtomatik yaratiladi (env faylda). SERVERDAN TASHQARIDA ham saqlang!
if ! grep -q '^BAM_BACKUP_PASSPHRASE=' /etc/barkamol.env; then
  P=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-32); echo "BAM_BACKUP_PASSPHRASE=$P" >> /etc/barkamol.env
  echo; echo "  !!! ZAXIRA PAROLI (passphrase): $P"; echo "      Uni parol menejerida/qog'ozda saqlang: serveringiz yo'qolsa, usiz Telegramdagi zaxirani ochib bo'lmaydi."; echo
fi
echo "0 3 * * * root /usr/local/bin/barkamol-backup" > /etc/cron.d/barkamol-backup

systemctl daemon-reload; systemctl enable --now barkamol
sleep 3; curl -fsS http://127.0.0.1:8000/api/v1/health && echo
# Nginx (domen berilsa avtomatik) + HTTPS
DOMAIN="${BAM_DOMAIN:-}"
if [ -z "$DOMAIN" ]; then read -r -p "Domen (masalan avto.example.uz; bo'sh qoldirsangiz keyinroq sozlaysiz): " DOMAIN || true; fi
if [ -n "$DOMAIN" ]; then
  sed "s/__DOMAIN__/$DOMAIN/g" "$REL/deploy/nginx.conf" > /etc/nginx/sites-available/barkamol
  ln -sfn /etc/nginx/sites-available/barkamol /etc/nginx/sites-enabled/barkamol
  rm -f /etc/nginx/sites-enabled/default
  nginx -t && systemctl reload nginx
  echo "HTTP tayyor: http://$DOMAIN  (DNS A-yozuv shu server IP'siga qaratilgan bo'lishi kerak)"
  read -r -p "Hozir HTTPS (Let's Encrypt) yoqilsinmi? [y/N] " YN || true
  HTTPS=0
  if [ "${YN:-n}" = "y" ] || [ "${YN:-n}" = "Y" ]; then
    certbot --nginx -d "$DOMAIN" --redirect --non-interactive --agree-tos --register-unsafely-without-email && HTTPS=1 || echo "Certbot muvaffaqiyatsiz — DEPLOY.md 6-bo'limga qarang."
  fi
  # Cookie "Secure" faqat HTTPS'da ishlaydi: HTTP'da yoqilsa kirib bo'lmaydi
  sed -i "s/^BAM_COOKIE_SECURE=.*/BAM_COOKIE_SECURE=$HTTPS/" /etc/barkamol.env
  systemctl restart barkamol
fi
echo "TAYYOR. Keyingi yangilanish: sudo bash $APP/current/deploy/update.sh yangi.zip"
echo "To'liq qo'llanma: $REL/DEPLOY.md"
