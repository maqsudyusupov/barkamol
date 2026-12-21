#!/bin/bash
# YANGILASH: sudo bash update.sh /yo'l/barkamol.zip   (yoki: barkamol-update yangi.zip)
# Ma'lumotlar (/opt/barkamol/data: baza + media + zaxira) va /etc/barkamol.env O'ZGARMAYDI. Jarayon:
#  1) zip tekshiriladi  2) baza zaxiralanadi  3) yangi kod bazaning NUSXASIDA sinab ko'riladi (migratsiya)
#  4) xizmat yangi versiyaga o'tadi va tekshiriladi  5) muammo bo'lsa AVTOMATIK eski versiyaga qaytadi.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Root sifatida ishga tushiring: sudo bash update.sh barkamol.zip"; exit 1; }
FORCE=0; ZIP=""
for a in "$@"; do [ "$a" = "--force" ] && FORCE=1 || ZIP="$a"; done
[ -f "$ZIP" ] || { echo "Foydalanish: sudo bash update.sh /yo'l/barkamol.zip [--force]"; exit 1; }
APP=${BAM_APP:-/opt/barkamol}; DATA=${BAM_DATA:-/opt/barkamol/data}; ENVF=${BAM_ENV_FILE:-/etc/barkamol.env}
[ -L "$APP/current" ] || { echo "XATO: avval install.sh bilan o'rnating."; exit 1; }
# Eski o'rnatish (/var/lib/barkamol) bo'lsa, ma'lumot BIR MARTA yangi data/ papkasiga ko'chiriladi
OLD=/var/lib/barkamol
if [ -f "$OLD/barkamol.db" ] && [ ! -f "$DATA/db/barkamol.db" ]; then
  echo "[0/6] Ma'lumotlar yangi data/ papkasiga ko'chirilmoqda…"
  systemctl stop barkamol
  mkdir -p "$DATA/db" "$DATA/media" "$DATA/backups"
  for f in barkamol.db barkamol.db-wal barkamol.db-shm; do [ -e "$OLD/$f" ] && mv "$OLD/$f" "$DATA/db/$f"; done
  [ -d "$OLD/media" ] && cp -a "$OLD/media/." "$DATA/media/" && mv "$OLD/media" "$OLD/media.eski"
  [ -d /var/backups/barkamol ] && cp -a /var/backups/barkamol/. "$DATA/backups/" 2>/dev/null || true
  sed -i '/^BAM_DB_PATH=/d;/^BAM_MEDIA_DIR=/d' "$ENVF"; grep -q '^BAM_DATA_DIR=' "$ENVF" || echo "BAM_DATA_DIR=$DATA" >> "$ENVF"
  chown -R barkamol:barkamol "$DATA"; echo "      Eski papka: $OLD (media.eski ichida nusxa qoldi; ishonch hosil qilgach o'chirishingiz mumkin)"
fi
BK="$DATA/backups"
# Ikki baza: akkaunt (accounts.db) va kontent (content.db). 2.8.x dan yangilashda faqat eski bitta baza bo'ladi (data/db/barkamol.db) —
# u yangi versiya birinchi ishga tushganda o'zi ikkiga ajratiladi (to'liq zaxira bilan).
DB=$(grep -E '^BAM_DB_PATH=' "$ENVF" | cut -d= -f2- || true)
if [ -z "$DB" ]; then if [ -f "$DATA/accounts/accounts.db" ]; then DB="$DATA/accounts/accounts.db"; else DB="$DATA/db/barkamol.db"; fi; fi
CDB=$(grep -E '^BAM_CONTENT_DB_PATH=' "$ENVF" | cut -d= -f2- || true); CDB="${CDB:-$DATA/content/content.db}"
TS=$(date +%Y%m%d-%H%M%S); NEW="$APP/releases/$TS"; PREV="$(readlink -f "$APP/current")"; TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "[1/6] Zip tekshirilmoqda…"
unzip -tq "$ZIP" >/dev/null || { echo "XATO: zip buzilgan."; exit 1; }
unzip -q "$ZIP" -d "$TMP"; SRC="$TMP/barkamol"; [ -d "$SRC/backend" ] || SRC="$TMP"
[ -f "$SRC/backend/app/__init__.py" ] || { echo "XATO: zip ichida backend/app topilmadi."; exit 1; }
if find "$SRC" -name '*.db' -o -name '*.db-wal' | grep -q .; then echo "XATO: zip ichida baza fayli bor — bunday zip qabul qilinmaydi (bazani yo'qotmaslik uchun)."; exit 1; fi
NEWV=$(grep -oP 'APP_VERSION\s*=\s*"\K[^"]+' "$SRC/backend/app/__init__.py"); OLDV=$(grep -oP 'APP_VERSION\s*=\s*"\K[^"]+' "$PREV/backend/app/__init__.py" || echo "?")
echo "      Hozirgi versiya: $OLDV  →  yangi: $NEWV"
if [ "$NEWV" = "$OLDV" ] && [ $FORCE = 0 ]; then echo "Versiya bir xil. Baribir yangilash uchun --force qo'shing."; exit 1; fi

echo "[2/6] Baza zaxiralanmoqda…"
mkdir -p "$BK"; PRE="$BK/pre-update-$TS.db"; PREC="$BK/pre-update-$TS.content.db"; chown barkamol:barkamol "$BK" 2>/dev/null || true
sqlite3 "$DB" ".backup '$PRE'"; echo "      $PRE"
if [ -f "$CDB" ]; then sqlite3 "$CDB" ".backup '$PREC'"; echo "      $PREC"; fi

echo "[3/6] Kod joylanmoqda…"
mkdir -p "$NEW"; cp -a "$SRC/." "$NEW/"; rm -rf "$NEW/data"      # kod ichidagi data/ ishlatilmaydi: haqiqiy ma'lumot $DATA da
getent group barkamol >/dev/null && chown -R root:barkamol "$NEW" && chmod -R g+rX "$NEW" || true
NEWSHA=$(sha256sum "$NEW/requirements.txt" | cut -d' ' -f1)
if [ "$NEWSHA" != "$(cat "$APP/.requirements.sha" 2>/dev/null || true)" ]; then
  echo "      Kutubxonalar yangilanmoqda…"; "$APP/venv/bin/pip" install -q -r "$NEW/requirements.txt"; echo "$NEWSHA" > "$APP/.requirements.sha"
fi

echo "[4/6] Yangi kod bazaning nusxasida sinab ko'rilmoqda (haqiqiy baza tegilmaydi)…"
COPY="$TMP/test.db"; cp "$PRE" "$COPY"; chmod 644 "$COPY"
CCOPY="$TMP/test.content.db"; [ -f "$PREC" ] && cp "$PREC" "$CCOPY" && chmod 644 "$CCOPY"
if ! (cd "$NEW/backend" && env $(grep -v '^#' "$ENVF" | xargs) BAM_DB_PATH="$COPY" BAM_CONTENT_DB_PATH="$CCOPY" \
      "$APP/venv/bin/python" -c "from app.db import connect, init_db; c=connect('$COPY'); init_db(c); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'; print('      migratsiya OK')"); then
  echo "XATO: yangi versiya bazaga mos kelmadi. Yangilanish BEKOR qilindi, sayt eski holatda ishlayapti."; rm -rf "$NEW"; exit 1
fi

echo "[5/6] Yangi versiyaga o'tilmoqda…"
ln -sfn "$NEW" "$APP/current"; systemctl restart barkamol
OK=0
for i in $(seq 1 30); do
  sleep 1
  H=$(curl -fsS http://127.0.0.1:8000/api/v1/health 2>/dev/null || true)
  if echo "$H" | grep -q "\"version\":\"$NEWV\""; then OK=1; break; fi
done
if [ $OK = 0 ]; then
  echo "XATO: yangi versiya ishga tushmadi — ESKI versiyaga qaytilmoqda…"
  ln -sfn "$PREV" "$APP/current"; systemctl restart barkamol; sleep 3
  curl -fsS http://127.0.0.1:8000/api/v1/health || true; echo
  echo "Eski versiya tiklandi. Xato jurnali: journalctl -u barkamol -n 50"; rm -rf "$NEW"; exit 1
fi

echo "[6/6] Tozalash…"
ls -1dt "$APP"/releases/* | tail -n +6 | xargs -r rm -rf          # oxirgi 5 ta versiya saqlanadi
ls -1t "$BK"/pre-update-*.db 2>/dev/null | tail -n +11 | xargs -r rm -f
install -m 755 "$NEW/deploy/backup.sh" /usr/local/bin/barkamol-backup 2>/dev/null || true
install -m 755 "$NEW/deploy/export-data.sh" /usr/local/bin/barkamol-export 2>/dev/null || true
install -m 755 "$NEW/deploy/import-data.sh" /usr/local/bin/barkamol-import 2>/dev/null || true
install -m 755 "$NEW/deploy/restore.sh" /usr/local/bin/barkamol-restore 2>/dev/null || true
if ! grep -q '^BAM_BACKUP_PASSPHRASE=' "$ENVF"; then   # eski o'rnatishlar: zaxira shifrlash paroli
  P=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-32); echo "BAM_BACKUP_PASSPHRASE=$P" >> "$ENVF"
  echo; echo "  !!! ZAXIRA PAROLI (passphrase): $P"; echo "      Uni serverdan TASHQARIDA saqlang (parol menejeri/qog'oz). Usiz shifrlangan zaxirani ochib bo'lmaydi."; echo
fi
[ -d /etc/systemd/system ] && install -m 644 "$NEW/deploy/barkamol.service" /etc/systemd/system/barkamol.service && systemctl daemon-reload || true
ln -sfn "$NEW/deploy/update.sh" /usr/local/bin/barkamol-update 2>/dev/null || true
echo "TAYYOR: $OLDV → $NEWV. Baza va yuklangan fayllar saqlandi."
echo "Orqaga qaytish kerak bo'lsa: sudo bash $NEW/deploy/rollback.sh"
