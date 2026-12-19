#!/bin/bash
# Kunlik zaxira (cron 03:00). Hammasi data/backups ichiga: baza snapshot'i (30 kun) + media nusxasi (rsync).
# Xavfsiz nusxa uchun data/backups'ni vaqti-vaqti bilan BOSHQA joyga ham nusxalang (DEPLOY.md, 8-bo'lim).
set -e
DATA=${BAM_DATA_DIR:-$(grep -E '^BAM_DATA_DIR=' /etc/barkamol.env 2>/dev/null | cut -d= -f2- | awk '{print $1}')}; DATA=${DATA:-/opt/barkamol/data}
OUT="$DATA/backups"; mkdir -p "$OUT/db" "$OUT/media"
sqlite3 "$DATA/db/barkamol.db" ".backup '$OUT/db/barkamol-$(date +%F).db'"
find "$OUT/db" -name 'barkamol-*.db' -mtime +30 -delete
[ -d "$DATA/media" ] && rsync -a "$DATA/media/" "$OUT/media/"
chown -R barkamol:barkamol "$OUT" 2>/dev/null || true
