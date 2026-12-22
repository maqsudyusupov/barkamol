# Security Policy

Design principle: **speed first**. Every protection runs in RAM or as a single indexed query; there is no heavy middleware. The target is a cheap VPS serving students on low-end Android phones and slow networks.

## Supported versions

Only the latest release receives security fixes.

| Version | Supported |
|---|---|
| 2.13.x | ✅ |
| 2.12.x | ❌ |
| 2.11.x | ⚠️ upgrade |
| < 2.11 | ❌ |

## Hardening notes (2.11)

- **Passwords:** Founder/Developer passwords need 12+ characters and may not be digits-only; common passwords (`12345678`, `qwerty123`, …) are rejected for every role, on creation, reset **and** self-service change (the change path previously skipped the role rule).
- **CSV exports** neutralise spreadsheet-formula injection (cells starting with `= + - @` get a leading apostrophe).
- **CSRF:** token + `Origin` check; a request without `Origin` but with `Sec-Fetch-Site: cross-site` is rejected too.
- **Errors:** every API response carries `X-Request-Id`; stack traces go only to the server-side error log (Developer panel), never to users.
- **Backups:** the nightly archive is AES-256 encrypted (`BAM_BACKUP_PASSPHRASE`) before it leaves the server; nothing is sent to Telegram unencrypted. Keep the passphrase **off the server** too. Restore drill: `barkamol-restore FILE --dry-run`.
- **Telegram bot:** long-polling only (no inbound webhook). Accounts are linked with a one-time 15-minute code.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private reporting: **Security → Advisories → "Report a vulnerability"** on this repository
(enable it under *Settings → Code security → Private vulnerability reporting*).
Include affected version, reproduction steps and impact. You will get an acknowledgement as soon as possible; please allow reasonable time for a fix before public disclosure.

## Protection layers (OWASP Top 10 / ASVS)

| Threat | Mitigation | Where |
|---|---|---|
| SQL injection | Parameterized queries only; dynamic identifiers come from internal allow-lists | `services/*` |
| XSS | Server-side sanitizer (tag/attribute allow-list, no `style`/`on*`), strict CSP (`script-src 'self'`, no inline), client `h()` helper refuses `javascript:` / `data:` URLs | `services/richtext.py`, `guard.py`, `js/core.js` |
| CSRF | Session-bound token (constant-time compare) + `SameSite=Lax` + `Origin` check on writes | `deps.py`, `guard.py` |
| Clickjacking | `X-Frame-Options: DENY`, `frame-ancestors 'none'` | `guard.py` |
| Brute force | 3 layers per 15 min: login+IP (5), login total (20), IP total (100). A stranger cannot lock a student out; identical error responses, timing equalized | `services/auth.py` |
| Passwords | Argon2id (m=19 MiB, t=2, p=1 — OWASP), max 3 concurrent hashes, transparent rehash on login | `security.py` |
| Sessions | 256-bit random token, only its SHA-256 stored; HttpOnly, SameSite, automatic `Secure` on HTTPS; single active session; idle + absolute timeouts; forced logout | `services/auth.py` |
| Rate limiting | App: per session 600/min (writes 240), login 20, upload 30, wide per-IP bucket. nginx: 40 r/s, login 30 r/min | `guard.py`, `deploy/nginx.conf` |
| Resource exhaustion | JSON ≤ 1 MB, uploads ≤ 5–50 MB by type, slowloris timeouts, `limit_conn` | `guard.py`, nginx |
| File uploads | Staff only; type from **magic bytes**; SVG/HTML rejected; extension/MIME allow-list; per-type size cap; sha256 file names; stored outside web root; streamed (never fully in RAM); served with `nosniff` + sandbox CSP | `routers/media.py`, `services/media.py` |
| Path traversal | Disk path derived only from the stored hash; user filename is display-only and sanitized | `services/media.py` |
| Authorization / IDOR | `require_role` on every endpoint; services verify ownership via `actor_id` (students own data, teachers own groups) | `deps.py`, `services/*` |
| SSRF / RCE / deserialization | The app makes no outbound requests; no `eval`, `exec`, `pickle`, `subprocess`, `yaml.load` | audit |
| Information leakage | Generic 500 message, `/docs` disabled by default, no `Server` header, no secrets in logs | `main.py`, `guard.py` |
| Configuration | `/etc/barkamol.env` mode 640, data dir 700/600, `UMask=0077`, systemd sandbox (`NoNewPrivileges`, empty `CapabilityBoundingSet`, `Protect*`, `Restrict*`) | `deploy/` |
| Data hygiene | Old login attempts (1 day) and expired sessions (7 days) pruned hourly | `services/maintenance.py` |

## Hardening options

Optional variables in `/etc/barkamol.env`: `BAM_RATE_API`, `BAM_RATE_WRITE`, `BAM_RATE_LOGIN`, `BAM_RATE_UPLOAD`, `BAM_MAX_FAILED_LOGINS`, `BAM_MAX_JSON_BYTES`.
Defaults are deliberately generous for a classroom or school Wi-Fi where many students share one IP.

## Operator checklist

- Dependencies (monthly): `/opt/barkamol/venv/bin/pip install pip-audit && /opt/barkamol/venv/bin/pip-audit -r /opt/barkamol/current/requirements.txt`
- OS: `sudo apt update && sudo apt upgrade` (OpenSSL, nginx); `certbot renew --dry-run`
- HSTS: `curl -sI https://YOUR_DOMAIN/app | grep -i strict-transport`
- Backups: daily via `deploy/backup.sh`; **test a restore** occasionally
- Use HTTPS in production; never expose `/docs` (`BAM_DOCS=0`)
- Never load demo data in production; use strong staff passwords (≥ 12 characters)

## Known limitations (deliberate)

- Uploaded images are not re-encoded (no Pillow: extra dependency and CPU). Content is verified by magic bytes and only trusted roles can upload.
- No JWT: server-side sessions are easy to revoke and need no signing key.
- Personal data is isolated in `data/accounts/accounts.db`; the content database (`content.db`) and the content pack contain no accounts, password hashes, avatars or author ids, so they can be given to other schools. Never share `accounts.db` or `data/backups/accounts/`.
- SQLite instead of PostgreSQL: single-node by design; run **one** uvicorn worker.
- The in-RAM rate limiter is per process (fine for a single worker).
- The Argon2 rehash path, nginx and systemd units are not covered by unit tests; verify on a staging server after changes.
