#!/bin/bash
# Arxivdagi ma'lumotni (export-data.sh yaratgan) shu serverdagi data/ ga tiklaydi. MAVJUD ma'lumot avval zaxiralanadi.
#   sudo bash import-data.sh arxiv.tar.gz
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Root sifatida ishga tushiring."; exit 1; }
A="${1:-}"; [ -f "$A" ] || { echo "Foydalanish: sudo bash import-data.sh arxiv.tar.gz"; exit 1; }
DATA=${BAM_DATA_DIR:-$(grep -E '^BAM_DATA_DIR=' /etc/barkamol.env 2>/dev/null | cut -d= -f2- | awk '{print $1}')}; DATA=${DATA:-/opt/barkamol/data}
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; tar -xzf "$A" -C "$T"
# yangi arxiv: accounts/accounts.db + content/content.db; eski arxiv (2.8.x): db/barkamol.db (ishga tushganda o'zi ajratiladi)
if [ -f "$T/data/accounts/accounts.db" ]; then CHK="$T/data/accounts/accounts.db"; elif [ -f "$T/data/db/barkamol.db" ]; then CHK="$T/data/db/barkamol.db"
else echo "XATO: arxivda baza topilmadi (accounts/accounts.db yoki db/barkamol.db)."; exit 1; fi
[ "$(sqlite3 "$CHK" 'PRAGMA integrity_check')" = ok ] || { echo "XATO: arxivdagi baza buzilgan."; exit 1; }
[ ! -f "$T/data/content/content.db" ] || [ "$(sqlite3 "$T/data/content/content.db" 'PRAGMA integrity_check')" = ok ] || { echo "XATO: arxivdagi kontent bazasi buzilgan."; exit 1; }
systemctl stop barkamol 2>/dev/null || true
if [ -f "$DATA/accounts/accounts.db" ] || [ -f "$DATA/db/barkamol.db" ]; then SAVE="$DATA/backups/before-import-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$SAVE"; for d in accounts content db; do [ -d "$DATA/$d" ] && mv "$DATA/$d" "$SAVE/$d"; done; [ -d "$DATA/media" ] && mv "$DATA/media" "$SAVE/media"; echo "Eski ma'lumot: $SAVE"; fi
mkdir -p "$DATA"; for d in accounts content db; do [ -d "$T/data/$d" ] && cp -a "$T/data/$d" "$DATA/$d"; done; cp -a "$T/data/media" "$DATA/media"
chown -R barkamol:barkamol "$DATA" 2>/dev/null || true
systemctl start barkamol 2>/dev/null || true; sleep 3
curl -fsS http://127.0.0.1:8000/api/v1/health && echo && echo "Tiklandi."
