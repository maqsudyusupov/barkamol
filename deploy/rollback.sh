#!/bin/bash
# Oldingi versiya kodiga qaytish (baza o'zgarmaydi; sxema faqat qo'shimcha bo'lgani uchun eski kod bilan ishlaydi).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Root sifatida ishga tushiring."; exit 1; }
APP=/opt/barkamol; CUR="$(readlink -f "$APP/current")"
PREV="$(ls -1dt "$APP"/releases/* | grep -vx "$CUR" | head -1 || true)"
[ -n "$PREV" ] || { echo "Oldingi versiya yo'q."; exit 1; }
ln -sfn "$PREV" "$APP/current"; systemctl restart barkamol; sleep 3
curl -fsS http://127.0.0.1:8000/api/v1/health; echo; echo "Qaytildi: $PREV"
