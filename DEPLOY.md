# Deploying Barkamol Avto Maktab on Linux

A complete production guide for **Ubuntu 22.04 / 24.04** or **Debian 12**.
Requirements: a server (1 vCPU / 1 GB RAM is enough), a domain name and root (sudo) access.

**Contents:** [Prepare](#1-prepare) · [Upload](#2-upload-the-release) · [Install](#3-one-command-install) · [Verify](#4-verify) · [Update](#5-update) · [HTTPS](#6-enable-https-later) · [Layout](#7-directories-and-settings) · [Operations](#8-operations) · [Data](#9-data-folder-backup-and-migration) · [Git workflow](#10-deploying-from-github) · [Performance](#11-performance-notes) · [Troubleshooting](#12-troubleshooting)

## 1. Prepare

1. Point a DNS **A record** at the server IP (`learn.example.com → 203.0.113.10`). Propagation can take a few minutes.
2. Log in: `ssh root@SERVER_IP`
3. Firewall (recommended):
   ```bash
   ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
   ```

## 2. Upload the release

Create a zip from the repository (no database or `data/` contents inside):

```bash
git archive --prefix=barkamol/ -o barkamol.zip HEAD
scp barkamol.zip root@SERVER_IP:/root/
```

## 3. One-command install

```bash
ssh root@SERVER_IP
cd /root && unzip -q barkamol.zip && sudo bash barkamol/deploy/install.sh /root/barkamol.zip
```

The script asks questions and then:

- installs Python, nginx, SQLite and certbot; creates the unprivileged `barkamol` system user;
- places the code under `/opt/barkamol/releases/…`, creates a virtualenv and installs dependencies;
- asks for the **Founder and Developer** usernames and passwords (min. 8 characters; use 12+ for staff), creates the database and ;
- enables the `barkamol` **systemd** service (starts on boot) with a hardened sandbox;
- asks for your **domain** and configures nginx (compression, caching, rate limits, 60 MB uploads);
- if you answer `y` to *Enable HTTPS?*, obtains a Let's Encrypt certificate with automatic renewal;
- locks down the data directory (`700` / `600`) and schedules a **daily 03:00 backup** (30 days kept).

Pre-seed the domain: `BAM_DOMAIN=learn.example.com sudo -E bash barkamol/deploy/install.sh /root/barkamol.zip`

## 4. Verify

```bash
curl -s http://127.0.0.1:8000/api/v1/health      # {"status":"ok",…,"version":"x.y.z"}
systemctl status barkamol --no-pager
```

Browse to `https://YOUR_DOMAIN` (landing page) and `https://YOUR_DOMAIN/app` (sign in).

## 5. Update

```bash
scp barkamol.zip root@SERVER_IP:/root/
ssh root@SERVER_IP
sudo bash /opt/barkamol/current/deploy/update.sh /root/barkamol.zip
```

The script: verifies the zip → backs up the database (`/opt/barkamol/data/backups/pre-update-*.db`) → tests the new code against a **copy** of the database → swaps releases → runs a health check → **rolls back automatically** on failure.
Database, uploads and `/etc/barkamol.env` are never touched; schema migrations are applied on startup.

- Manual rollback: `sudo bash /opt/barkamol/current/deploy/rollback.sh`
- A zip with the same `APP_VERSION` is refused (override with `--force`). Bump `APP_VERSION` in `backend/app/__init__.py` for every release.
- A zip that contains a `*.db` file is refused.
- The last 5 releases are kept in `/opt/barkamol/releases/`.

> **nginx and systemd changes:** `update.sh` replaces application code only. When a release changes `deploy/nginx.conf` or `deploy/barkamol.service` (for example 2.3.0 added rate limits and sandboxing), apply them by hand:
> ```bash
> # systemd unit
> sudo cp /opt/barkamol/current/deploy/barkamol.service /etc/systemd/system/barkamol.service
> sudo systemctl daemon-reload && sudo systemctl restart barkamol
> # nginx: compare first — certbot edits this file when HTTPS is enabled
> diff /etc/nginx/sites-available/barkamol <(sed "s/__DOMAIN__/YOUR_DOMAIN/g" /opt/barkamol/current/deploy/nginx.conf)
> sudo nginx -t && sudo systemctl reload nginx
> ```

## 6. Enable HTTPS later

If you skipped it during install:

```bash
certbot --nginx -d YOUR_DOMAIN --redirect
certbot renew --dry-run          # test automatic renewal
```

Since v2.3.0 the session cookie's `Secure` flag is set **automatically** when the request arrives over HTTPS, so no manual env change is needed. Strict-Transport-Security is also sent only on HTTPS.

## 7. Directories and settings

| Path | Purpose |
|---|---|
| `/opt/barkamol/current` | symlink to the active release; `/opt/barkamol/releases/` keeps the last 5 |
| `/opt/barkamol/venv` | Python virtualenv |
| `/opt/barkamol/data/accounts/accounts.db` | **accounts database** — users, students, groups, finance, attempts, usage history (personal data) |
| `/opt/barkamol/data/content/content.db` | **content database** — questions, tests, tickets, lessons, materials, road signs, media index |
| `/opt/barkamol/data/media` | uploaded images / video / PDF (content files and profile avatars) |
| `/opt/barkamol/data/backups` | backups |
| `/etc/barkamol.env` | configuration (untouched by updates) |
| `/etc/nginx/sites-available/barkamol` | nginx site |

After editing `/etc/barkamol.env`: `systemctl restart barkamol`. Variables are listed in [README → Configuration](README.md#-configuration) and `deploy/barkamol.env.example`.

## 8. Operations

```bash
journalctl -u barkamol -n 50 --no-pager     # warnings and errors only (access log is disabled)
systemctl restart barkamol
barkamol-backup                             # take a backup now

# user / password management
cd /opt/barkamol/current/backend && \
  sudo -u barkamol env $(grep -v '^#' /etc/barkamol.env | xargs) \
  /opt/barkamol/venv/bin/python -m app.manage --help
```

**Restore from a daily backup**

```bash
systemctl stop barkamol
B=/opt/barkamol/data/backups
cp $B/accounts/accounts-YYYY-MM-DD.db /opt/barkamol/data/accounts/accounts.db     # accounts only, or…
cp $B/content/content-YYYY-MM-DD.db   /opt/barkamol/data/content/content.db       # …content only (the two are independent files)
chown -R barkamol:barkamol /opt/barkamol/data
rm -f /opt/barkamol/data/*/*.db-wal /opt/barkamol/data/*/*.db-shm
systemctl start barkamol
```

## 9. Data folder: backup and migration

All mutable data lives in **one folder**, `/opt/barkamol/data/` (`accounts/`, `content/`, `media/`, `backups/`). Code is separate, so replacing code never endangers the database or uploads.

- **Full export archive:** `sudo barkamol-export` → `/root/barkamol-data-DATE.tar.gz` (consistent snapshot while the site is running).
- **New server:** run `install.sh`, copy the archive over, then `sudo barkamol-import /root/barkamol-data-DATE.tar.gz`. Existing data is preserved under `data/backups/before-import-*`.
- **Manual:** `systemctl stop barkamol && rsync -a /opt/barkamol/data/ NEW_SERVER:/opt/barkamol/data/`
- Different location: set `BAM_DATA_DIR=/mnt/disk/barkamol-data` in `/etc/barkamol.env`.
- Legacy installs (`/var/lib/barkamol`) are migrated automatically by `update.sh` on the first update.

## 10. Deploying from GitHub

`data/` is git-ignored (only `.gitkeep` and `README.txt` are tracked), so the database and uploads never reach the repository.

```bash
git archive --prefix=barkamol/ -o barkamol.zip HEAD   # tracked files only
scp barkamol.zip root@SERVER_IP:/root/
ssh root@SERVER_IP 'sudo bash /opt/barkamol/current/deploy/update.sh /root/barkamol.zip'
```

Never commit `/etc/barkamol.env`, database files or backups.

## 11. Performance notes

- nginx serves JS/CSS directly with 1-year caching (versioned with `?v=`), gzip, error-only logging, upstream keep-alive, request rate/connection limits.
- The app caches rendered pages in memory; static asset URLs change automatically on update.
- SQLite: WAL, 16 MB cache, mmap, in-memory temp tables, all lookups indexed.
- uvicorn: **one worker**, `--no-access-log`, `--log-level warning`. This comfortably serves hundreds of students; the Battle background task and the in-RAM rate limiter assume a single process. **Do not add `--workers`.**
- Uploaded images/video are cached by browsers for 1 day.

## 12. Troubleshooting

| Symptom | Fix |
|---|---|
| Cannot sign in over plain HTTP | Check `BAM_COOKIE_SECURE`; leave it `0` (or unset) on HTTP, or enable HTTPS |
| `502 Bad Gateway` | `systemctl status barkamol`, `journalctl -u barkamol -n 50` |
| `403 bad_origin` on writes | The browser's `Origin` host differs from the site host — check `proxy_set_header Host $host;` in nginx |
| `429` errors for a whole classroom | Raise `BAM_RATE_API` / `BAM_RATE_WRITE` in `/etc/barkamol.env` and restart |
| `413` on upload | Respect type limits (images 5 MB, GIF 10, PDF 20, video 50); nginx allows 60 MB |
| Certbot fails | Check the A record points at the server and port 80 is open |
| Locked-out account | `python -m app.manage force-logout --username …` or `reset-password` |

## 10. Two databases, one content pack per school

Since 2.9.0 the data is split into two SQLite files so that a school's *content* can be sold or moved without touching anyone's *personal* data:

| File | Holds | Share with other schools? |
|---|---|---|
| `data/accounts/accounts.db` | users, students, teachers, groups, enrollments, payments, attempts, mistakes, XP, friends, battles, audit log, usage history, assignments, progress | **Never** |
| `data/content/content.db` | question bank and categories, tests, tickets, exam profiles, lessons, materials, road signs, help page, media index | Yes (via a content pack) |

Both files are opened by one connection (`ATTACH`), so queries and joins work unchanged. There are no foreign keys across the two files; links (e.g. an attempt's `question_id`) are logical.

**Selling / installing content for another school**

```bash
# on your server — builds a zip with content.db + media files, WITHOUT accounts, avatars or author ids
cd /opt/barkamol/current/backend && sudo -u barkamol env $(grep -v '^#' /etc/barkamol.env | xargs) \
  /opt/barkamol/venv/bin/python -m app.manage export-content /root/content-pack.zip

# on the customer's fresh install (service stopped): load the pack
systemctl stop barkamol
sudo -u barkamol env $(grep -v '^#' /etc/barkamol.env | xargs) \
  /opt/barkamol/venv/bin/python -m app.manage import-content /root/content-pack.zip
systemctl start barkamol
```

`import-content` replaces the content database (the previous one is saved next to it as `*.before-import-*.bak`) and refuses to run if the accounts database already has attempts or assignments, unless `--force` is given. Each school keeps its own `accounts.db`; the content pack is the only thing you hand over.

**Upgrading from 2.8.x or older (single database):** nothing to do. On the first start the content tables are moved into `content.db`, cross-database foreign keys are dropped, and a full copy of the old database is kept as `accounts.db.pre-split.bak`. `update.sh` backs up both files and tests the migration on a copy before switching.

*Note:* SQLite commits each file separately in WAL mode, so a power cut at the exact moment of a write that touches both files could in theory leave them one step apart. Daily backups (both files) cover this.

## 11. Encrypted backups and Telegram

`barkamol-backup` (cron, 03:00) snapshots both databases, verifies them, packs them into one AES-256-encrypted archive (`data/backups/offsite/barkamol-DATE.tgz.enc`) and **sends it to every active Developer account linked to the Telegram bot**. Archives over 47 MB are split into 45 MB parts (`cat barkamol-*.tgz.enc.part* > barkamol.tgz.enc` to join). The result is written to `data/backups/status.json`; the Developer panel and the `/system/health` report show a warning if the last good backup is older than 36 h or nothing left the server.

1. Create a bot with @BotFather, put `BAM_TELEGRAM_TOKEN` and `BAM_TELEGRAM_BOT` into `/etc/barkamol.env`, `systemctl restart barkamol`.
2. As the Developer: **Profile → Telegram → get code**, send `/start CODE` to the bot.
3. **Save `BAM_BACKUP_PASSPHRASE` somewhere outside the server** (`install.sh`/`update.sh` print it once). Without it the archives cannot be opened.
4. Restore drill (do it once now, then monthly): `sudo barkamol-restore barkamol-DATE.tgz.enc --dry-run`; real restore = same command without `--dry-run` (current data is moved to `data/backups/before-restore-*`).


## 12. Telegram reminders (v2.11)
Requires the bot from §11. Founders set each group's weekly lesson times under **Tizim → Eslatmalar**; students link Telegram in Profile and can turn reminders off. The job runs every 5 minutes (`reminders` in Tizim → Holat → background jobs). Disable globally in Tizim → Sozlamalar. Database changes are applied automatically by numbered migrations on start-up (`schema_version`).


## 13. Loading the Prava content pack (v2.12)
The pack (`prava-content.zip`) is delivered separately. **This deletes all existing questions, tests, tickets, lessons, materials and road signs.**
```bash
sudo systemctl stop barkamol
cd /opt/barkamol/current/backend
set -a; . /etc/barkamol.env; set +a
/opt/barkamol/venv/bin/python -m app.prava_import /root/prava-content.zip          # dry run: shows the plan
/opt/barkamol/venv/bin/python -m app.prava_import /root/prava-content.zip --yes    # apply
# add --force if students already have mistakes/bookmarks/assignments; --attach-candidates for the 7 uncertain images
chown -R barkamol: /opt/barkamol/data 2>/dev/null || true   # keep file ownership of the service user
sudo systemctl start barkamol
```
Backups `*.before-prava-<time>.bak` are written next to each database.
