#!/bin/bash
# Kunlik zaxira (cron 03:00). Bajaradi:
#   1) ikkala bazaning izchil snapshot'i  2) butunlik tekshiruvi (integrity_check + foydalanuvchilar soni)
#   3) bitta arxiv -> gzip -> AES-256 shifrlash (BAM_BACKUP_PASSPHRASE)  4) shifrlangan arxivni Telegram orqali Dasturchi(lar)ga yuborish
#   5) yuborilgan fayl shifrdan qaytarilib qayta tekshiriladi (tiklash sinovi)  6) data/backups/status.json (tizim paneli va ogohlantirish shu faylni o'qiydi)
# Shifrsiz holda Telegramga HECH NARSA yuborilmaydi (shaxsiy ma'lumot). Parolni (passphrase) serverdan TASHQARIDA ham saqlang — usiz arxivni ochib bo'lmaydi.
set -uo pipefail
ENVF=${BAM_ENV_FILE:-/etc/barkamol.env}
getv() { local v="${!1:-}"; [ -n "$v" ] && { echo "$v"; return; }; grep -E "^$1=" "$ENVF" 2>/dev/null | head -1 | cut -d= -f2- | awk '{print $1}'; }
DATA=$(getv BAM_DATA_DIR); DATA=${DATA:-/opt/barkamol/data}
PASS=$(getv BAM_BACKUP_PASSPHRASE); TOKEN=$(getv BAM_TELEGRAM_TOKEN); EXTRA_CHAT=$(getv BAM_BACKUP_CHAT_ID)
OUT="$DATA/backups"; TS=$(date +%F); NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
mkdir -p "$OUT/accounts" "$OUT/content" "$OUT/media" "$OUT/offsite"
ERR=""; VERIFIED=false; SENT=false; OFFSITE=false; SIZE=0
fail() { ERR="${ERR:+$ERR; }$1"; }

ACC="$DATA/accounts/accounts.db"; CON="$DATA/content/content.db"
if [ -f "$ACC" ]; then
  sqlite3 "$ACC" ".backup '$OUT/accounts/accounts-$TS.db'" || fail "accounts snapshot xatosi"
  [ -f "$CON" ] && { sqlite3 "$CON" ".backup '$OUT/content/content-$TS.db'" || fail "content snapshot xatosi"; }
else   # hali bo'linmagan eski baza
  mkdir -p "$OUT/db"; sqlite3 "$DATA/db/barkamol.db" ".backup '$OUT/db/barkamol-$TS.db'" || fail "snapshot xatosi"
fi
find "$OUT/accounts" "$OUT/content" "$OUT/db" "$OUT/offsite" \( -name '*.db' -o -name '*.enc' -o -name '*.part*' \) -mtime +30 -delete 2>/dev/null || true
[ -d "$DATA/media" ] && rsync -a "$DATA/media/" "$OUT/media/" || true

# --- butunlik tekshiruvi
check_db() { [ "$(sqlite3 "$1" 'PRAGMA integrity_check' 2>/dev/null)" = ok ]; }
SNAP="$OUT/accounts/accounts-$TS.db"; [ -f "$SNAP" ] || SNAP="$OUT/db/barkamol-$TS.db"
if check_db "$SNAP" && [ "$(sqlite3 "$SNAP" 'SELECT COUNT(*) FROM users' 2>/dev/null || echo 0)" -gt 0 ]; then VERIFIED=true; else fail "snapshot butunlik tekshiruvidan o'tmadi"; fi

# --- shifrlangan arxiv
if [ -z "$PASS" ]; then
  fail "BAM_BACKUP_PASSPHRASE yo'q: shifrlangan tashqi nusxa va Telegram yuborish o'chirilgan"
else
  T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
  cp "$SNAP" "$T/"; [ -f "$OUT/content/content-$TS.db" ] && cp "$OUT/content/content-$TS.db" "$T/"
  tar -C "$T" -czf "$T/pack.tgz" $(cd "$T" && ls *.db)
  ENC="$OUT/offsite/barkamol-$TS.tgz.enc"
  if BAM_P="$PASS" openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -in "$T/pack.tgz" -out "$ENC" -pass env:BAM_P; then
    SIZE=$(stat -c %s "$ENC"); OFFSITE=false
    # tiklash sinovi: shifrdan qaytarib butunlikni tekshirish
    mkdir -p "$T/v"; if BAM_P="$PASS" openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$ENC" -pass env:BAM_P | tar -xz -C "$T/v" 2>/dev/null \
       && check_db "$(ls "$T"/v/accounts-*.db "$T"/v/barkamol-*.db 2>/dev/null | head -1)"; then :; else VERIFIED=false; fail "shifrlangan arxiv tiklash sinovidan o'tmadi"; fi
    # --- Telegram: Dasturchi(lar) chat ID lari bazadan (Profil -> Telegram orqali ulangan) + ixtiyoriy BAM_BACKUP_CHAT_ID
    if [ -n "$TOKEN" ]; then
      CHATS=$(sqlite3 "$ACC" "SELECT t.chat_id FROM telegram_links t JOIN users u ON u.id=t.user_id WHERE u.role='developer' AND u.status='active'" 2>/dev/null || true)
      CHATS=$(printf '%s\n%s\n' "$CHATS" "$EXTRA_CHAT" | sed '/^$/d' | sort -u)
      if [ -z "$CHATS" ]; then fail "Telegram: Dasturchi akkaunti botga ulanmagan (Profil -> Telegram)"; else
        FILES=("$ENC"); if [ "$SIZE" -gt 47000000 ]; then split -b 45M -d "$ENC" "$ENC.part"; FILES=("$ENC".part*); fi
        ALLOK=true
        for c in $CHATS; do for f in "${FILES[@]}"; do
          curl -fsS --max-time 180 -F chat_id="$c" -F caption="Barkamol zaxira $TS ($(basename "$f"))" -F document=@"$f" \
            "https://api.telegram.org/bot$TOKEN/sendDocument" >/dev/null 2>&1 || ALLOK=false
        done; done
        [ "$SIZE" -gt 47000000 ] && rm -f "$ENC".part*
        if $ALLOK; then SENT=true; OFFSITE=true; else fail "Telegramga yuborib bo'lmadi"; fi
      fi
    else fail "BAM_TELEGRAM_TOKEN yo'q: Telegramga yuborilmadi"; fi
  else fail "shifrlash xatosi"; fi
fi

# --- holat fayli (tizim paneli o'qiydi). last_ok = lokal snapshot sog'lom; tashqi nusxa holati alohida ko'rsatiladi.
BK_NOW="$NOW" BK_VER="$VERIFIED" BK_SENT="$SENT" BK_OFF="$OFFSITE" BK_SIZE="$SIZE" BK_ERR="$ERR" python3 - "$OUT/status.json" <<'PY'
import json, os, sys
e = os.environ
t = lambda k: e[k] == "true"
json.dump({"last_ok": e["BK_NOW"] if t("BK_VER") else None, "verified": t("BK_VER"), "telegram_sent": t("BK_SENT"), "offsite": t("BK_OFF"),
           "size_bytes": int(e["BK_SIZE"] or 0), "last_error": e["BK_ERR"] or None, "at": e["BK_NOW"]}, open(sys.argv[1], "w"))
PY
chown -R barkamol:barkamol "$OUT" 2>/dev/null || true
[ -z "$ERR" ] || { echo "ZAXIRA OGOHLANTIRISH: $ERR" >&2; exit 1; }
echo "Zaxira tayyor: $TS (tashqi nusxa: $OFFSITE, Telegram: $SENT)"
