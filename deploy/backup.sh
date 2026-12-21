#!/bin/bash
# Kunlik zaxira (cron 03:00). Hammasi data/backups ichiga: ikkala baza snapshot'i (30 kun) + media nusxasi (rsync).
#   backups/accounts/  — akkauntlar bazasi (SHAXSIY ma'lumot: o'quvchilar, moliya, tarix) — ehtiyot qiling
#   backups/content/   — kontent bazasi (savollar, testlar, darslar, materiallar)
# Xavfsiz nusxa uchun data/backups'ni vaqti-vaqti bilan BOSHQA joyga ham nusxalang (DEPLOY.md, 8-bo'lim).
set -e
DATA=${BAM_DATA_DIR:-$(grep -E '^BAM_DATA_DIR=' /etc/barkamol.env 2>/dev/null | cut -d= -f2- | awk '{print $1}')}; DATA=${DATA:-/opt/barkamol/data}
OUT="$DATA/backups"; mkdir -p "$OUT/accounts" "$OUT/content" "$OUT/media"
if [ -f "$DATA/accounts/accounts.db" ]; then
  sqlite3 "$DATA/accounts/accounts.db" ".backup '$OUT/accounts/accounts-$(date +%F).db'"
  [ -f "$DATA/content/content.db" ] && sqlite3 "$DATA/content/content.db" ".backup '$OUT/content/content-$(date +%F).db'"
else   # hali bo'linmagan eski baza
  mkdir -p "$OUT/db"; sqlite3 "$DATA/db/barkamol.db" ".backup '$OUT/db/barkamol-$(date +%F).db'"
fi
find "$OUT/accounts" "$OUT/content" "$OUT/db" -name '*.db' -mtime +30 -delete 2>/dev/null || true
[ -d "$DATA/media" ] && rsync -a "$DATA/media/" "$OUT/media/"
chown -R barkamol:barkamol "$OUT" 2>/dev/null || true
