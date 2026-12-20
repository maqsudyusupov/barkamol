<div align="center">

# 🚗 Barkamol Avto Maktab

**A modern, fast, self-hosted theory-learning platform for driving schools.**
Practice tests, exam simulation, group management, finance and a multiplayer quiz — in a single lightweight FastAPI app.

![Version](https://img.shields.io/badge/version-2.3.1-6e8efb?style=flat-square)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?style=flat-square&logo=sqlite&logoColor=white)
![Frontend](https://img.shields.io/badge/frontend-vanilla%20JS-F7DF1E?style=flat-square&logo=javascript&logoColor=black)
![Tests](https://img.shields.io/badge/tests-215%20passing-2ea44f?style=flat-square)
![UI language](https://img.shields.io/badge/UI-Uzbek%20🇺🇿-1eb53a?style=flat-square)

[Features](#-features) · [Quick start](#-quick-start) · [Deployment](#-deployment) · [Configuration](#-configuration) · [Security](#-security) · [Changelog](CHANGELOG.md)

</div>

> [!NOTE]
> The user interface is in **Uzbek**. Code, documentation and commit history are in English.
> The repository ships **no official question bank** and no license file yet — see [Before you go live](#-before-you-go-live).

<!--
  Add screenshots here, e.g.:
  <p align="center"><img src="docs/screenshots/dashboard-dark.png" width="820" alt="Student dashboard (dark)"></p>
-->

---

## ✨ Features

### For students
- **Practice mode** with instant answers and explanations, and **exam mode** with a timer, results revealed only after submission, and resume-after-refresh.
- **Tickets**, **marathons** (20–200 questions), **daily study**, a **mistakes list** (a mistake is "mastered" after 3 correct answers in a row), topic analytics, goals, weekly progress and streaks.
- **Road-sign library** with groups, meanings and similar-sign hints; **lesson mini-tests**.
- **XP ranking** (group / branch / global, weekly and all-time), **14 medals** with 8+ levels, **friends** and profiles, optional Telegram-style **online / last-seen** status.
- **Battle** — a Kahoot-style multiplayer quiz (Accuracy or Kahoot-style scoring), with hidden results until everyone finishes and automatic handling of inactive players.
- Attendance, payments and debt overview, messages and notifications.

### For teachers
- Own groups only: results, hardest questions, attendance, time spent on tests.
- Create questions, tests, lessons (Notion-style **block editor**) and materials; assign them to groups.
- **Assignment center** — bulk assign / revoke many lessons, materials and tests to many groups at once.
- Practice together with students ("Solve tests" — not saved, never affects ranking).

### For the founder / owner
- Dashboard, users, branches / courses / groups / enrollments, course pricing.
- **Finance:** contracts, payments (append-only, refunds recorded as entries), debtors CSV, expenses, reports, printable receipts. Integer UZS only.
- Content approval queue, exam profiles, announcements, popups, help page, audit log.
- **Usage statistics:** who is online, daily / weekly / monthly activity, devices, hourly charts.

### For the developer (super-admin)
- Manages every account type (including founders), trash purge, medal thresholds, help content.

### Platform
- **Roles:** Developer › Founder › Teacher › Student — enforced on every endpoint.
- **One account = one active session.**
- **Media:** JPG/PNG/WebP (5 MB), GIF (10 MB), MP4/WebM (50 MB), PDF (20 MB). Type is detected from file **content**; SVG/HTML are rejected; deduplicated by hash.
- **Trash bin** for everything deletable, with role-based restore.
- A 2026 question bank import (139 tickets, 1351 questions) from a bundled text source (`backend/data_src/`).

## 🎨 Design & performance

- **Apple "Liquid Glass"** look: graphite / ice / silver palette, thin Fresnel edges, SVG refraction on high-end Chromium, **dark theme first**.
- **Adaptive quality** (`frontend/js/quality.js`): picks `q-high` / `q-mid` / `q-low` from device memory, CPU cores, network, reduced-motion and measured frame time. Low tier disables blur, shadows and animations — the UI stays clean on cheap Android phones and slow connections.
- **Mobile-first:** bottom tab bar with a "More" sheet, large tap targets, no hamburger menu.
- [Phosphor](https://phosphoricons.com) vector icons, system fonts only (no external requests), CSP-safe styling.
- Backend: pooled SQLite connections (WAL, mmap), server-side page cache, hot-path single-query aggregations, nginx serves static assets with 1-year versioned caching, gzip.

## 🧰 Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn (single worker), pure-ASGI security layer |
| Database | SQLite in WAL mode (no external DB needed) |
| Auth | Server-side sessions (HttpOnly cookie), Argon2id, CSRF token |
| Frontend | Vanilla JS, HTML, CSS — no build step, no framework |
| Deploy | Ubuntu / Debian, systemd, nginx, Let's Encrypt |
| Tests | pytest (215 passing) |

## 🚀 Quick start

### Windows (two double-clicks)

1. Install **Python 3.11+** (tick *Add python.exe to PATH*).
2. Double-click `setup.bat` — installs dependencies, asks for a Developer username/password (≥ 12 characters), optionally loads demo data (answer `h`).
3. Double-click `run.bat` → open <http://127.0.0.1:8000>.

### Linux / macOS / manual

```bash
git clone https://github.com/<your-username>/barkamol.git
cd barkamol/backend

python3 -m venv .venv && source .venv/bin/activate
pip install -r ../requirements.txt

export BAM_DEVELOPER_USERNAME=dev
export BAM_DEVELOPER_PASSWORD='a-strong-passphrase-2026'
python -m app.seed            # create DB + developer account
python -m app.demo            # optional demo data
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000> (landing page) or <http://127.0.0.1:8000/app> (sign in).

Windows PowerShell equivalents: `python -m venv .venv`, `.venv\Scripts\Activate.ps1`, `$env:BAM_DEVELOPER_USERNAME = "dev"`.
A VS Code debug profile is included (`.vscode/launch.json` → **Barkamol: FastAPI**).

### Demo accounts (only if demo data was loaded)

| Role | Username | Password |
|---|---|---|
| Teacher | `ustoz1`, `ustoz2` | `Demo12345` |
| Student | `ali`, `vali`, `sami` | `Demo12345` |
| Developer / Founder | the one you created | the one you chose |

> Never load demo data in production.

### First walkthrough

1. Sign in as Developer → **Users → + Founder**. Sign in as Founder → create a branch, course and group; set course pricing.
2. **Users → + Student** → enroll in a course (a contract is created automatically) → record a payment under **Finance**.
3. **Questions** (or JSON import) → **Tests** → publish → assign to a group.
4. Sign in as the student in a separate browser window and try practice, an exam and a Battle.

## 🛠 CLI tools

Run from `backend/` with the virtualenv active:

```bash
python -m app.manage create-student  --username ali --password '…' --first-name Ali --last-name Valiyev --birth-date 2005-03-21 --course-start-date 2026-11-01
python -m app.manage create-teacher  --username ustoz1 --password '…' --first-name Bobur --last-name Karimov --birth-date 1990-05-10
python -m app.manage list-users [--role student]
python -m app.manage reset-password  --username ali --password '…'
python -m app.manage force-logout    --username ali
python -m app.manage check               # pre-flight check (OK / WARNING / ERROR)
python -m app.manage media-gc [--apply]  # find / delete unused uploads
python -m app.bank_import                # load the bundled 2026 question bank
python -m pytest                         # run the test suite
```

Load test: `python scripts/loadtest.py --users 50 --password …` (goal: p95 < 1 s, 0 errors).

## ☁️ Deployment

One command on a fresh Ubuntu 22.04/24.04 or Debian 12 server (1 vCPU / 1 GB RAM is enough):

```bash
sudo bash barkamol/deploy/install.sh /root/barkamol.zip
```

It installs Python, nginx and certbot, creates a locked-down `barkamol` system user and a systemd service, imports the question bank, configures nginx, optionally issues a Let's Encrypt certificate and schedules daily backups. Updates are one command with automatic rollback:

```bash
sudo bash /opt/barkamol/current/deploy/update.sh /root/barkamol.zip
```

Full guide → **[DEPLOY.md](DEPLOY.md)**

## 🔧 Configuration

All settings are environment variables (production: `/etc/barkamol.env`, see `deploy/barkamol.env.example`).

| Variable | Default | Description |
|---|---|---|
| `BAM_DATA_DIR` | `<repo>/data` | Root for all mutable data (`db/`, `media/`, `backups/`) |
| `BAM_DB_PATH` | `<data>/db/barkamol.db` | SQLite file (rarely needed) |
| `BAM_MEDIA_DIR` | `<data>/media` | Uploaded files |
| `BAM_SESSION_TTL_MIN` | `720` | Absolute session lifetime (minutes) |
| `BAM_SESSION_IDLE_MIN` | `120` | Idle timeout (minutes) |
| `BAM_MAX_FAILED_LOGINS` | `5` | Failed attempts per login+IP before lockout |
| `BAM_LOCKOUT_WINDOW_MIN` | `15` | Lockout window (minutes) |
| `BAM_MIN_PASSWORD_LEN` | `8` | Minimum student/teacher password length (staff ≥ 12) |
| `BAM_COOKIE_SECURE` | auto | `Secure` flag is set automatically on HTTPS requests |
| `BAM_DOCS` | `0` | Set `1` to expose `/docs` (development only) |
| `BAM_RATE_API` / `_WRITE` / `_LOGIN` / `_UPLOAD` | `600` / `240` / `20` / `30` | Per-minute rate limits |
| `BAM_MAX_JSON_BYTES` | `1048576` | Max JSON request body |

## 🔒 Security

Argon2id passwords, server-side sessions, CSRF token + Origin check, strict CSP, 3-layer brute-force lockout, in-RAM rate limiting, streaming content-sniffed uploads, role checks on every endpoint, hardened nginx and systemd units.
Details and how to report a vulnerability → **[SECURITY.md](SECURITY.md)**.

## ⚠️ Before you go live

1. **No official question bank is included.** The bundled 2026 text source and the demo's 25 sample questions are provided for convenience; you are responsible for the legality and correctness of the content you publish.
2. **Exam profiles are unverified samples.** The "NAMUNA" profiles (20 questions / 25 min / pass at 18) stay in draft and are hidden from students until you verify them against an official source and publish.
3. Some open items from the original specification (§17.1) use founder-editable defaults under **System → Settings**.
4. Configure **HTTPS, backups and a load test** before real users arrive (see [DEPLOY.md](DEPLOY.md)).
5. Real Argon2 and the nginx/systemd configs are covered by manual verification on a server, not by the unit tests.

## 🗂 Project structure

```
barkamol/
├─ backend/
│  ├─ app/
│  │  ├─ main.py  config.py  db.py  deps.py  security.py  guard.py  errors.py
│  │  ├─ seed.py  demo.py  manage.py  bank_import.py
│  │  ├─ routers/     auth, founder, content, teacher, student, battles, social,
│  │  │               profile, notifications, media, site
│  │  └─ services/    business logic (auth, finance, exam, battles, assignments, usage, …)
│  ├─ data_src/       bundled 2026 question bank (text source)
│  └─ tests/          215 tests (service level + security)
├─ frontend/
│  ├─ index.html  app.html  404.html
│  ├─ css/            tokens.css  glass.css  landing.css  app.css
│  └─ js/             core, app, quality, icons, student, teacher, founder, battle, …
├─ deploy/            install / update / rollback / backup / export / import, nginx, systemd
├─ scripts/           loadtest.py
├─ data/              runtime data (git-ignored)
├─ DEPLOY.md  SECURITY.md  CHANGELOG.md  CONTRIBUTING.md
└─ setup.bat  run.bat  requirements.txt
```

## 🤝 Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License & credits

No license has been chosen yet; until one is added (`LICENSE`), all rights are reserved by the author.
Icons: [Phosphor Icons](https://phosphoricons.com) (MIT). Design: custom Apple-style glass system in `frontend/css/tokens.css` and `glass.css`.
