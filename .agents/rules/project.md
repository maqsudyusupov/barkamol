# Barkamol Avto Maktab – project notes

Self-hosted theory-learning platform for driving schools (v2.12.x). UI is in Uzbek; code, docs, commits in English. Code comments/log messages are often Uzbek.

## Stack
- Backend: FastAPI + SQLite (WAL), argon2-cffi, pytest + httpx (~253 tests). Python 3.11+.
- Frontend: vanilla JS (no build step), PWA (`frontend/sw.js`, manifest). Scripts are plain globals loaded via script tags, so avoid redeclaring top-level names (`const`/`function`) across files (this caused a 2.12.2 bug; see `backend/tests/test_frontend_globals.py`).
- Lint: `ruff.toml`. CI: `.github/workflows/tests.yml`.

## Layout
- `backend/app/`: `main.py` (app, background sweeper every 30s, Telegram poller, hourly prune), `config.py`, `db.py` (acquire/release connections), `security.py`, `guard.py`, `errors.py` (ServiceError), `migrations.py`, `seed.py`, `demo.py`, `manage.py` (CLI), importers (`bank_import`, `pack_import`, `prava_import`).
- `backend/app/routers/`: thin HTTP layer (auth, student, teacher, founder, battles, social, media, content, site, profile, notifications).
- `backend/app/services/`: business logic (exam, finance, battles, flashcards, achievements, reminders, telegram, i18n, etc.). Put logic here, not in routers.
- `backend/tests/`: pytest suite. Run from `backend/`: `pytest`.
- `frontend/`: `index.html` (landing), `app.html` (app), `js/` per role/feature (student, teacher, founder, finance, battle...), `css/` (tokens, glass, app, landing).
- `data/`: SQLite DBs (`accounts/`, `content/`) and hashed webp media. Don't edit or commit.
- Also: `deploy/`, `docs/`, `scripts/`, `README.md`, `CHANGELOG.md`, `DEPLOY.md`, `SECURITY.md`.

## Roles
student, teacher, founder/owner, developer (super-admin).

## Run
`run.bat` (or `setup.bat` first): in `backend/`, activate `.venv`, `uvicorn app.main:app --reload` at http://127.0.0.1:8000.

## Conventions
- Update `CHANGELOG.md` (Keep a Changelog, semver) and bump version for changes; keep tests passing and add regression tests for fixes.
- The repo ships no question bank, only demo questions plus the Prava content pack importer.
