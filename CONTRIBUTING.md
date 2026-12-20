# Contributing

Thanks for your interest! Bug reports, ideas and pull requests are welcome.

## Ground rules
- **Security issues:** do not open a public issue — see [SECURITY.md](SECURITY.md).
- Keep it light: no heavy frameworks, no build step for the frontend, no new runtime dependency without a strong reason. Performance on low-end Android phones is a feature.
- The UI language is Uzbek; code, comments, docs and commit messages are English.

## Development setup
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r ../requirements.txt
python -m pytest              # all tests must pass
BAM_DEVELOPER_USERNAME=dev BAM_DEVELOPER_PASSWORD='a-strong-passphrase-2026' python -m app.seed
python -m app.demo            # optional demo data
uvicorn app.main:app --reload
```

## Pull requests
1. Fork and create a branch (`feat/…`, `fix/…`).
2. Add or update tests for behavior changes (`backend/tests/`).
3. Run `python -m pytest`.
4. Update `CHANGELOG.md` (Unreleased section) and docs if behavior or configuration changes.
5. Bump `APP_VERSION` in `backend/app/__init__.py` only when cutting a release.
6. Describe *what* and *why* in the PR; include screenshots for UI changes (dark + light, mobile width).

## Code style
- Python: type hints where useful, parameterized SQL only, role checks on every new endpoint (`require_role`), ownership checks in services.
- Frontend: vanilla JS, use the `h()` helper (never `innerHTML` with user data), icons from `js/icons.js`, colors/spacing from `css/tokens.css`.
- Animations: `transform`/`opacity` only; respect the `q-low` tier.
