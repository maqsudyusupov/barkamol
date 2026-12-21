#!/bin/bash
# Shifrlangan zaxirani (Telegramdan olingan barkamol-YYYY-MM-DD.tgz.enc) shu serverda TIKLASH.
#   sudo bash restore.sh barkamol-2026-12-21.tgz.enc [--dry-run]
# Joriy bazalar avval data/backups/before-restore-* ga ko'chiriladi. --dry-run: faqat shifrni ochib, butunlikni tekshiradi (tiklamaydi).
# Bo'lingan fayl (.part00, .part01) bo'lsa avval:  cat barkamol-*.tgz.enc.part* > barkamol.tgz.enc
set -euo pipefail
F="${1:-}"; DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
[ -f "$F" ] || { echo "Foydalanish: sudo bash restore.sh fayl.tgz.enc [--dry-run]"; exit 1; }
ENVF=${BAM_ENV_FILE:-/etc/barkamol.env}
DATA=${BAM_DATA_DIR:-$(grep -E '^BAM_DATA_DIR=' "$ENVF" 2>/dev/null | cut -d= -f2- | awk '{print $1}')}; DATA=${DATA:-/opt/barkamol/data}
PASS=${BAM_BACKUP_PASSPHRASE:-$(grep -E '^BAM_BACKUP_PASSPHRASE=' "$ENVF" 2>/dev/null | cut -d= -f2- | awk '{print $1}')}
[ -n "$PASS" ] || read -r -s -p "Zaxira paroli (passphrase): " PASS; echo
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
BAM_P="$PASS" openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$F" -pass env:BAM_P | tar -xz -C "$T" || { echo "XATO: shifrni ochib bo'lmadi (parol noto'g'ri yoki fayl buzilgan)."; exit 1; }
A=$(ls "$T"/accounts-*.db "$T"/barkamol-*.db 2>/dev/null | head -1 || true); C=$(ls "$T"/content-*.db 2>/dev/null | head -1 || true)
[ -n "$A" ] || { echo "XATO: arxivda akkaunt bazasi yo'q."; exit 1; }
[ "$(sqlite3 "$A" 'PRAGMA integrity_check')" = ok ] || { echo "XATO: akkaunt bazasi buzilgan."; exit 1; }
[ -z "$C" ] || [ "$(sqlite3 "$C" 'PRAGMA integrity_check')" = ok ] || { echo "XATO: kontent bazasi buzilgan."; exit 1; }
echo "Arxiv sog'lom: foydalanuvchilar $(sqlite3 "$A" 'SELECT COUNT(*) FROM users'), savollar $( [ -n "$C" ] && sqlite3 "$C" 'SELECT COUNT(*) FROM questions' || echo '-')"
[ $DRY = 1 ] && { echo "(dry-run: tiklanmadi)"; exit 0; }
[ "$(id -u)" = 0 ] || { echo "Tiklash uchun root kerak."; exit 1; }
systemctl stop barkamol 2>/dev/null || true
SAVE="$DATA/backups/before-restore-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$SAVE"
for d in accounts content db; do [ -d "$DATA/$d" ] && mv "$DATA/$d" "$SAVE/$d"; done
mkdir -p "$DATA/accounts" "$DATA/content"
cp "$A" "$DATA/accounts/accounts.db"; [ -z "$C" ] || cp "$C" "$DATA/content/content.db"
chown -R barkamol:barkamol "$DATA" 2>/dev/null || true
systemctl start barkamol 2>/dev/null || true; sleep 3
curl -fsS http://127.0.0.1:8000/api/v1/health && echo && echo "Tiklandi. Eski ma'lumot: $SAVE"
