# Barkamol Avto Maktab

**A complete theory-learning and driving-school management platform**

FastAPI · SQLite · Vanilla JavaScript · HTML & CSS

![Version](https://img.shields.io/badge/version-2.3.0-blue)
![Python](https://img.shields.io/badge/python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)

## Overview

Barkamol Avto Maktab is a self-hosted learning platform for a driving school. It combines practice and examination tools for students, lesson and result management for teachers, and finance, organization, and reporting tools for founders and administrators.

The interface is responsive, available in Uzbek, and includes light and dark themes.

## Highlights

### Learning

- Timed and untimed exams
- Practice mode with instant answers and explanations
- Marathons and daily learning goals
- Topic-based weakness analysis
- Exam tickets and a searchable question bank
- Mistake tracking with mastery progression
- Study streaks, weekly goals, and XP-based rankings
- Lesson tests and road-sign training

### Battles

- Create live multiplayer quizzes
- Accuracy and Kahoot-style game modes
- 5–40 questions per battle
- Automatic handling of inactive participants
- Battle history and results

### People and Organization

- Role-based accounts: Developer, Founder, Teacher, and Student
- Branches, courses, groups, enrollments, and contracts
- One active session per account
- Student profiles, friends, achievements, and medals
- Attendance and detailed student activity reports

### Founder and Finance

- User and organization management
- Contract and payment tracking
- Debt and repayment reporting
- CSV exports
- Expense records and financial summaries
- Teacher content approval
- Audit and system logs

### Media and Content

- Images, GIFs, video, PDF, and rich lesson content
- Content attachments for questions, lessons, materials, announcements, and messages
- Deduplicated local file storage
- Content versioning and trash/restore workflows
- Bulk assignment and course-group attachments

### Security

- HttpOnly session cookies
- CSRF protection
- Login attempt limits and account lockouts
- Server-side role checks
- Strict content-security headers
- Local SQLite data storage
- Audit logging
- Optional API documentation disabled by default

## Technology

| Area | Technology |
| --- | --- |
| Backend | Python, FastAPI |
| Database | SQLite with WAL mode |
| Frontend | HTML, CSS, Vanilla JavaScript |
| Authentication | Secure cookies and Argon2 password hashing |
| Deployment | systemd, Nginx, and optional HTTPS |
| Platform | Windows, Linux, and macOS |

## Quick Start on Windows

### Requirements

- Python 3.11 or newer
- Microsoft Edge or Google Chrome
- Visual Studio Code with the Python extension is recommended

### Automated setup

1. Extract the project archive.
2. Run `setup.bat`.
3. Enter a Developer username and password.
4. Optionally enter a Founder account.
5. Run `run.bat`.
6. Open <http://127.0.0.1:8000>.

`setup.bat` creates the Python virtual environment, installs dependencies, initializes the database, creates the administrator account, imports the 2026 ticket set, and optionally adds demo data.

Stop the server with `Ctrl+C` in the terminal window.

### Demo accounts

Demo accounts are created only when demo data is explicitly installed.

| Role | Username | Password |
| --- | --- | --- |
| Developer / Founder | Account created during setup | Account created during setup |
| Teacher | `ustoz1`, `ustoz2` | `Demo12345` |
| Student | `ali`, `vali`, `sami` | `Demo12345` |

Do not install demo data on a production system.

## Manual Setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r ..\requirements.txt

$env:BAM_DEVELOPER_USERNAME = "dev"
$env:BAM_DEVELOPER_PASSWORD = "StrongPassword-2026"
$env:BAM_FOUNDER_USERNAME = "founder"
$env:BAM_FOUNDER_PASSWORD = "StrongFounderPassword-2026"

python -m app.seed
python -m app.demo
uvicorn app.main:app --reload --port 8000
```

On macOS or Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r ../requirements.txt

export BAM_DEVELOPER_USERNAME="dev"
export BAM_DEVELOPER_PASSWORD="StrongPassword-2026"

python -m app.seed
python -m app.demo
uvicorn app.main:app --reload --port 8000
```

Open:

- Landing page: <http://127.0.0.1:8000/>
- Application and login: <http://127.0.0.1:8000/app>
- Health endpoint: <http://127.0.0.1:8000/api/v1/health>

If PowerShell blocks virtual-environment activation:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Visual Studio Code

1. Open the project folder in VS Code.
2. Open **Terminal → New Terminal**.
3. Activate `backend\.venv`.
4. Select the interpreter with **Python: Select Interpreter**.
5. Press `Ctrl+Shift+D`, choose **Barkamol: FastAPI**, and press `F5`.

Initialize the database with `python -m app.seed` before first launch.

## Command-Line Tools

Run these commands from `backend` with the virtual environment active:

```powershell
# Account management
python -m app.manage create-student --username ali --password Password1234 --first-name Ali --last-name Valiev --birth-date 2005-03-21 --course-start-date 2026-11-01
python -m app.manage create-teacher --username teacher1 --password Password1234 --first-name Bobur --last-name Karimov --birth-date 1990-05-10
python -m app.manage list-users --role student
python -m app.manage reset-password --username ali --password NewPassword1234
python -m app.manage force-logout --username ali

# Maintenance
python -m app.manage check
python -m app.manage media-gc
python -m app.manage media-gc --apply

# Tests
python -m pytest
```

Dates use the `YYYY-MM-DD` format.

## Data Storage

All mutable application data is stored outside the source directories:

```text
data/
├── db/
│   └── barkamol.db
├── media/
└── backups/
```

This layout keeps database, uploads, and backups separate from application code. Existing `backend/data` installations are migrated automatically on first launch.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `BAM_DATA_DIR` | `<project>/data` | Root directory for database, media, and backups |
| `BAM_DB_PATH` | `<data>/db/barkamol.db` | SQLite database path |
| `BAM_MEDIA_DIR` | `<data>/media` | Uploaded media directory |
| `BAM_SESSION_TTL_MIN` | `720` | Maximum session lifetime |
| `BAM_SESSION_IDLE_MIN` | `120` | Idle session timeout |
| `BAM_MAX_FAILED_LOGINS` | `5` | Failed login threshold |
| `BAM_LOCKOUT_WINDOW_MIN` | `15` | Login lockout duration |
| `BAM_MIN_PASSWORD_LEN` | `8` | Minimum password length |
| `BAM_COOKIE_SECURE` | `0` | Set to `1` behind HTTPS |
| `BAM_DOCS` | `0` | Set to `1` to enable API documentation |
| `BAM_MAX_JSON_BYTES` | `1048576` | Maximum JSON request size |

## Production Deployment

Complete Ubuntu deployment instructions are available in [DEPLOY.md](DEPLOY.md).

The deployment scripts install Python, create a virtual environment and system service, configure Nginx, set up HTTPS support, and create scheduled backups.

### First installation

```bash
scp barkamol.zip root@SERVER_IP:/root/
ssh root@SERVER_IP
unzip -q barkamol.zip
sudo bash barkamol/deploy/install.sh /root/barkamol.zip
```

Configure the domain and environment in `/etc/barkamol.env`, then restart the service:

```bash
systemctl restart barkamol
systemctl status barkamol --no-pager
```

### Updating

```bash
scp barkamol.zip root@SERVER_IP:/root/
ssh root@SERVER_IP
sudo bash /opt/barkamol/current/deploy/update.sh /root/barkamol.zip
```

Updates preserve the database, media, and `/etc/barkamol.env`. The update script:

1. Validates the release archive.
2. Backs up the database.
3. Tests the new release against a copy of the database.
4. Switches to the new release.
5. Runs a health check.
6. Rolls back automatically if validation fails.

For manual rollback:

```bash
sudo bash /opt/barkamol/current/deploy/rollback.sh
```

Important server paths:

| Path | Purpose |
| --- | --- |
| `/opt/barkamol/current` | Active application |
| `/opt/barkamol/releases` | Previous release directories |
| `/opt/barkamol/data` | Database, media, and backups |
| `/etc/barkamol.env` | Server configuration |
| `/etc/nginx/sites-available/barkamol` | Nginx configuration |

## Project Structure

```text
barkamol/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── routers/
│   │   └── services/
│   ├── tests/
│   └── data_src/
├── frontend/
│   ├── index.html
│   ├── app.html
│   ├── css/
│   └── js/
├── deploy/
├── scripts/
├── setup.bat
├── run.bat
└── requirements.txt
```

## Important Before Launch

1. The question bank is not included as a production examination database.
2. Demo questions are examples and must not be treated as official examination questions.
3. Imported official questions and exam profiles require legal review and verification before publication.
4. Configure HTTPS, load limits, monitoring, and backups before production use.
5. Run `python -m app.manage check` and the test suite before deployment.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `python` is not recognized | Install Python and enable **Add python.exe to PATH**, or use `py` |
| `No module named fastapi` | Activate the virtual environment and install `requirements.txt` |
| `No module named app` | Run commands from the `backend` directory |
| Port 8000 is already in use | Run Uvicorn on another port, for example `--port 8001` |
| An old page remains in the browser | Reload with `Ctrl+F5` |
| Account is active on another device | Sign out from the other session or use `force-logout` |
| Database needs a clean reset | Stop the app and remove `data/db/barkamol.db`, then run `python -m app.seed` |

## Documentation

- [Deployment guide](DEPLOY.md)
- [Security policy](SECURITY.md)
- [Changelog](CHANGELOG.md)

## Credits

- Icons: [Phosphor Icons](https://phosphoricons.com/) — MIT
- Interface: Responsive glass-style design using `frontend/css/tokens.css` and `frontend/css/glass.css`
