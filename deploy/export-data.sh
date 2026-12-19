#!/bin/bash
# Boshqa serverga ko'chirish / to'liq zaxira: data/ papkasini (baza + media) BITTA arxivga yig'adi (zaxira papkasisiz).
#   sudo bash export-data.sh [chiqish.tar.gz]
set -euo pipefail
DATA=${BAM_DATA_DIR:-$(grep -E '^BAM_DATA_DIR=' /etc/barkamol.env 2>/dev/null | cut -d= -f2- | awk '{print $1}')}; DATA=${DATA:-/opt/barkamol/data}
OUT="${1:-/root/barkamol-data-$(date +%F).tar.gz}"; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/data/db"; sqlite3 "$DATA/db/barkamol.db" ".backup '$T/data/db/barkamol.db'"      # sayt ishlab turganda ham izchil nusxa
[ -d "$DATA/media" ] && cp -a "$DATA/media" "$T/data/media" || mkdir -p "$T/data/media"
tar -czf "$OUT" -C "$T" data
echo "Tayyor: $OUT ($(du -h "$OUT" | cut -f1)). Yangi serverda: sudo bash import-data.sh $OUT"
