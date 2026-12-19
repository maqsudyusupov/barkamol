#!/bin/bash
# Arxivdagi ma'lumotni (export-data.sh yaratgan) shu serverdagi data/ ga tiklaydi. MAVJUD ma'lumot avval zaxiralanadi.
#   sudo bash import-data.sh arxiv.tar.gz
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Root sifatida ishga tushiring."; exit 1; }
A="${1:-}"; [ -f "$A" ] || { echo "Foydalanish: sudo bash import-data.sh arxiv.tar.gz"; exit 1; }
DATA=${BAM_DATA_DIR:-$(grep -E '^BAM_DATA_DIR=' /etc/barkamol.env 2>/dev/null | cut -d= -f2- | awk '{print $1}')}; DATA=${DATA:-/opt/barkamol/data}
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; tar -xzf "$A" -C "$T"
[ -f "$T/data/db/barkamol.db" ] || { echo "XATO: arxivda data/db/barkamol.db yo'q."; exit 1; }
[ "$(sqlite3 "$T/data/db/barkamol.db" 'PRAGMA integrity_check')" = ok ] || { echo "XATO: arxivdagi baza buzilgan."; exit 1; }
systemctl stop barkamol 2>/dev/null || true
if [ -f "$DATA/db/barkamol.db" ]; then SAVE="$DATA/backups/before-import-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$SAVE"; mv "$DATA/db" "$SAVE/db"; [ -d "$DATA/media" ] && mv "$DATA/media" "$SAVE/media"; echo "Eski ma'lumot: $SAVE"; fi
mkdir -p "$DATA"; cp -a "$T/data/db" "$DATA/db"; cp -a "$T/data/media" "$DATA/media"
chown -R barkamol:barkamol "$DATA" 2>/dev/null || true
systemctl start barkamol 2>/dev/null || true; sleep 3
curl -fsS http://127.0.0.1:8000/api/v1/health && echo && echo "Tiklandi."
