# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).
Older entries were condensed when the documentation was translated to English.

## [2.13.1] — 2026-12-22

### Changed
- **Leaderboard UI/UX:** redesigned the scope and period filters as full-width iOS 18 segmented controls with matching icons for every option, and tucked the scoring rules into a collapsible details box.

### Fixed
- Eliminated the last conflicting `.btn.ghost.on` color override and bumped the Service Worker cache version so active segmented buttons always render crisp white text and icons on blue.

## [2.13.0] — 2026-12-22

### Added
- **Battle question preloading:** all questions (without correct answers) are fetched in a single request (`GET /api/v1/battles/{id}/questions`) and images are prefetched during the countdown, with millisecond-accurate `starts_in_ms` synchronization and a `POST /api/v1/battles/{id}/served` signal so slow connections do not lag behind between questions.
- **Profile tabs:** consolidated all account settings (privacy, Telegram reminders, appearance & language) into a single **Settings** tab alongside **Overview** (including teacher group quick-access buttons) and **Personal info**.

### Changed
- **Privacy:** online status / last activity and birthday visibility are now **hidden by default** for every student; each is an independent toggle in the profile. Online visibility uses a new `students.show_presence` column (default 0), so every existing student starts hidden; the legacy `show_online` column is no longer used.
- **Settings UI:** privacy, appearance, Telegram reminders, and daily goal reminders use toggle switches instead of checkboxes, with a short description per setting.
- **Profile photo controls:** replaced the wide "Upload" button with compact icon buttons (`Add profile pic` and `Delete profile pic`).
- **Navigation & icon buttons:** converted text-only links ("Back", "Details", "Review", "Profile", "Open", "Continue", "See all", pager controls) across student and teacher views into proper icon-assisted buttons.
- The in-app "Page not found" screen offers "Go to home" and "Back" buttons instead of plain text.

### Fixed
- Fixed CSS color overrides where active segmented buttons (`.seg .btn.on` / `.btn.ghost.on`, e.g. on the Leaderboard page) rendered blue text on a blue background, and `.btn.ghost.danger` lost its ghost tint.
- Fixed uneven alignment of the "Friends" and "Leaderboard" buttons on the student profile page.
- Fixed broken `javascript:history.back()` links in teacher student-detail and attempt-review pages (which were stripped by XSS `href` sanitization) by replacing them with proper `<button>` controls.
- Fixed `python -m app.demo` failing with `weak_password` after `demo12345` was added to `COMMON_PASSWORDS` (updated demo password to `Demo-2026!`).
- Removed the `Pillow` test-only dependency from `test_prava_import.py` so the full test suite (256 tests) runs cleanly with only `requirements.txt`.

### Tests
- Updated the presence test for the hidden-by-default behaviour and added a regression test for battle question preloading and `mark_served`.
## [2.12.3] — 2026-12-22

### Changed
- Refreshed the landing page and app with a flatter iOS 18-inspired visual style, including updated system colors, full-width navigation bars, and simplified cards, buttons, tabs, and controls.
- Synchronized browser and PWA theme colors with the updated dark and light palettes.

## [2.12.2] — 2026-12-22

### Fixed
- Developer, Founder and Teacher dashboards could not load: `insight.js` redeclared the `LEVEL` and `barChart` names used by other scripts (`founderOverview` / `teacherRiskCard is not defined`).
- The “At-risk” and “State exam” pages showed “Page not found” (the same cause).
- Weak passwords (`12345678`, `password`, `qwerty123`, etc.) are rejected again.


## [2.12.1] — 2026-12-22
### Fixed
- Prava importer failed with `FOREIGN KEY constraint failed` on databases whose older tables still carried foreign keys to the content tables. FK enforcement is now suspended only for the import transaction (restored afterwards), and nullable references to deleted rows are set to NULL. Regression test added (253 tests).

## [2.12.0] — 2026-12-22 (Prava content pack + multilingual questions)
### Added
- **Languages in tests:** questions can carry `i18n` translations (`krill` = Uzbek Cyrillic, `rus` = Russian) next to the base Uzbek Latin text. Students pick the language in the question screen (language bar) or in Profile → Appearance → "Savollar tili"; the choice is stored per browser. Works in practice/exam runs, answer feedback, review, mistakes, bookmarks, flashcards, sign quiz and road-sign lists. Missing translations fall back to Latin. Explanations stay hidden until answered (same rule as before). Editing a question keeps its translations (dropped only if the option count changes).
- **Default image:** every question without a picture now shows `default.jpg`.
- **Importer `python -m app.prava_import PACK.zip`:** dry run by default; `--yes` applies; `--force` when students already have mistakes/bookmarks/assignments; `--attach-candidates` attaches uncertain image matches. Validates the whole pack first, backs up both DBs, then deletes ALL old questions/tickets/tests/lessons/materials/road signs and loads the pack in a single transaction (1120 questions in 56 tickets of 20, 8 topics, 91 signs). Attempt history, accounts and finance data are kept. Idempotent.
- Road signs: `i18n` column (name/meaning/group in Cyrillic and Russian).
### Notes
- XP/scoring rules are untouched. 8 new tests (252 total).

## [2.11.0] — 2026-12-22 (audit report, Phase 1)
### Platform
- **T-12** Numbered migrations (`app/migrations.py`) with a `schema_version` table; each migration runs once inside a transaction and rolls back on failure. Existing databases start at baseline 1.
- **T-19** Simulator rules (question count, duration, pass %) moved to `system_settings` (defaults unchanged: 20 / 25 min / 90%). XP rules are untouched.
- **R-01/R-02** Developer/Founder "Tizim → Holat" panel (latency, disk, DB sizes, backup, background jobs) and Developer-only "Xato jurnali" (search by request code).
- **B-08** Audit log filters (action, object, dates, text), before/after diff view, Developer CSV export.
### Teachers & founders
- **U-01** "At-risk" students (inactivity, low accuracy, many open mistakes, absences, near exam with low readiness) for teachers and founders.
- **U-02** Group heat-map (students × topics). **U-03** private teacher notes per student (author-only edit).
- **B-01** Founder home: attention list, 6-month charts, branch comparison. **B-04** State-exam results (date, result, attempt, pass rate by month/group/teacher, readiness forecast).
### Students
- **O-03** Per-option "why this is wrong" notes + "Xato tahlili" with lesson link. **O-04** Road-sign flashcards (Leitner boxes) and mini-quiz. **O-05** "Muammo bor" question reports with staff triage (3 distinct reports auto-flag a question for review).
- **O-08** Telegram reminders: lesson time (group schedule), weekly balance, daily goal, teacher/admin messages. Per-user opt-out and a global switch.
- **D-02** Menu grouped into sections. None of the new features award XP.

## [2.10.0] — 2026-12-21 (audit report, Phase 0 "quick wins")
### Security / reliability
- **T-01** Founder/Developer password rule is now enforced when changing one's own password; common/digits-only passwords rejected.
- **T-04** CSV formula-injection protection for all exports.
- **T-05** `Sec-Fetch-Site: cross-site` mutating requests without `Origin` are rejected.
- **T-09** Encrypted nightly backup of both databases (AES-256), **sent to the Developer via Telegram**, verified by decrypting and integrity-checking the result; `barkamol-restore` tool with `--dry-run`; backup status file read by the Developer panel and warnings.
- **T-10** Background sweeper no longer swallows errors: failures are counted, logged, shown in `/system/health` and alert the Developer on Telegram after 3 consecutive failures.
- **T-11** `X-Request-Id` on every API response; server-side error log (`error_log`) with stack traces, `GET /system/errors` (Developer only); health report with p50/p95 latency, disk, DB/WAL sizes, backup status.
- **T-16** Dependency ranges are major-bounded; CI now runs `ruff` (errors only) and `pip-audit`.
### Added
- **Telegram bot** (optional, `BAM_TELEGRAM_TOKEN`): Profile → Telegram links an account with a one-time code; long-polling, no webhook.
### UX / accessibility
- **D-01** Larger, higher-contrast question text and options; clear disabled state for "Next".
- **D-07** Keyboard answering (1–4 / A–D, ← →, Enter), visible focus rings, `prefers-reduced-motion`, screen-reader timer announcement every minute, optional large-text mode.
- **D-03 / D-04 / D-05 / D-09 / D-10 / D-12** One main "what now?" action on the dashboard (duplicate tiles removed); debt moved out of the gold highlight; "Hali yo'q" empty states; manual light-mode switch (Profile → Ko'rinish); manifest colours and separate maskable icons; tap an image to zoom.
- **T-07 / T-17** SECURITY/README/CHANGELOG brought up to date.

## [2.9.0] — 2026-12-21
### Changed
- **Two databases.** Personal data (users, students, groups, finance, attempts, mistakes, XP, friends, battles, audit log, usage history, assignments) now lives in `data/accounts/accounts.db`; reusable content (question bank, tests, tickets, exam profiles, lessons, materials, road signs, help page, media index) lives in `data/content/content.db`. The content database is attached to the same connection, so service code and joins are unchanged; cross-database foreign keys were removed (links are logical).
- Data folder layout: `data/accounts/`, `data/content/`, `data/media/`, `data/backups/{accounts,content,media}/`. New setting `BAM_CONTENT_DB_PATH`.
- `backup.sh`, `export-data.sh`, `import-data.sh`, `update.sh`, `install.sh` handle both files (old single-DB archives are still accepted).
### Added
- **Content packs:** `python -m app.manage export-content pack.zip` / `import-content pack.zip [--force]` — content database + media files, with account traces (author ids, avatars, announcement images) stripped. Lets the same platform and content be sold to other driving schools.
- **Automatic migration** of existing installs (2.8.x and older): content tables are moved to `content.db` on first start; a full copy is kept as `accounts.db.pre-split.bak`.
- Tests for the split, the migration from a legacy single-file database and the content pack round trip (222 total).

## [2.8.0] — 2026-12-21
### Added
- **Exam date and study plan:** students set an exam date (Analytics → Goals); the dashboard shows days left and a recommended daily question count based on unseen questions, active mistakes and due reviews. Advisory only — goals and scoring are not changed.
- **Spaced repetition:** a mastered mistake is scheduled for review after 1 → 3 → 7 → 14 → 30 days. A "Takrorlash" button on the dashboard starts a review session (`review_only`); a wrong answer returns the question to the active mistakes list. Existing mastered mistakes are scheduled automatically on upgrade.
- **Faster loading (PWA app-shell cache):** `/sw.js` caches the app shell and static assets (versioned by `APP_VERSION`); API responses are never cached. This is *not* offline practice — tests still need a connection.
### Database
- New columns (added automatically): `student_learning_goals.exam_date`, `student_mistakes.review_stage`, `student_mistakes.next_review_at`.

## [2.7.0] — 2026-12-21
### Added
- **Exam readiness score (0–100)** with a label (Boshlang'ich → Imtihonga tayyor): recent accuracy, topic coverage, latest exam/simulator results and mistakes backlog, plus up to three concrete tips. Shown on the dashboard and the analytics page (`GET /student/readiness`).
- **Saved questions:** a ☆ Save button on every question, a new "Saqlanganlar" page with personal notes, and a "practice from saved" mode (`saved_only`). Endpoints: `GET /student/bookmarks`, `PUT|DELETE /student/bookmarks/{qid}`; new table `student_bookmarks`.
- **Daily quests** (answer the daily target, work on 3 mistakes, finish a test with 80%+). Purely motivational — they do not award XP, so the scoring rules are unchanged.
- **Activity calendar** (12-week heatmap, `GET /student/activity`) on the analytics page.
- `docs/ROADMAP.md` with the gap analysis and the planned next steps.
- 2 new test groups (bookmarks / saved practice, readiness / quests / calendar).

## [2.6.1] — 2026-12-20
### Changed
- **Palette refinement:** lime is now reserved for primary actions (call-to-action buttons, logo, small progress accents). Active navigation, selected tabs/filters, links, icons and step badges use periwinkle (`--primary`, new `--grad-2`), which reads as more professional and keeps lime meaningful.
- Brighter, layered aurora background (periwinkle + frozen-water glows, including a soft central glow) so the dark theme no longer looks flat black.
- Landing "full page" screenshot now captures every section.

## [2.6.0] — 2026-12-20
### Changed
- **New palette: black · lime · periwinkle · frozen water** (`css/tokens.css`). Near-black base, lime (`#c6f432`) as the primary accent with dark text on lime surfaces, periwinkle and icy-aqua glass glows and Fresnel edges. Light theme: frozen-water background, black text, periwinkle links, lime buttons.
- Hero, landing panels, tiles, progress bars and the landing road illustration restyled to the palette; new `--on-grad` token guarantees readable text on lime.
- README screenshots regenerated.

## [2.5.0] — 2026-12-20
### Changed
- **New colour system** (`css/tokens.css`): deep ink-violet background instead of near-black graphite; indigo → violet → sky gradient accent; violet/blue iridescent glass edges; brighter aurora background. Light theme redone as pearl-lavender with lavender, peach, mint and pink pastels. Hard-coded steel-blue colours in the hero, landing panels, buttons and progress bars were replaced with tokens.
- Quick-link tiles are now pastel "tinted glass" with icon badges.
- **Icon and element sizes** unified: one icon scale (text 1.25em, buttons 1.3em, headings 1.1em), larger sidebar / tab bar / mobile sheet icons, clearer stat, table, tab and hero typography.
- Browser `theme-color` updated; all README screenshots regenerated.

## [2.4.0] — 2026-12-20
### Added
- `docs/screenshots/` — 39 screenshots of the student, teacher, founder and developer interfaces, the landing page, mobile views and the light theme, shown in a README gallery.
### Removed
- The bundled question bank (`backend/data_src/avtotest_2026.txt`). `install.sh` and `setup.bat` no longer import questions automatically, and the "Load tickets into the database" button / `POST /founder/tickets/import` endpoint were removed. The importer remains available as `python -m app.bank_import --file QUESTIONS.txt`.
### Changed
- README, DEPLOY and tests updated accordingly (214 tests).

## [2.3.1] — 2026-12-20
### Changed
- Documentation rewritten in English and adapted for GitHub: new `README.md` (badges, feature overview, quick start, configuration), `DEPLOY.md`, `SECURITY.md` (with a vulnerability-reporting policy) and this changelog.
### Added
- `CONTRIBUTING.md`, GitHub issue / pull-request templates and a CI workflow that runs the test suite on Python 3.11 and 3.12.
- Deployment guide now explains how to apply nginx / systemd changes after an update.

## [2.3.0] — 2026-12 — Security audit and hardening
### Added
- `app/guard.py`: lightweight pure-ASGI protection layer — strict CSP (external font hosts removed; `base-uri`, `object-src`, `form-action`), HSTS on HTTPS, Permissions-Policy, COOP/CORP, hidden `Server` header, request-size limits (JSON 1 MB), `Origin` check on writes, in-RAM rate limiting **per session** (classmates behind one IP do not block each other) plus a wide per-IP bucket.
- Hourly pruning of old login attempts (1 day) and revoked sessions (7 days).
- Client `h()` helper refuses `javascript:` / `data:` URLs.
- nginx rate-limit zones, slowloris timeouts, hidden-file block, dedicated upload limit; hardened systemd unit; data directory `700` / `600`.
- `SECURITY.md`; 13 new security tests (215 total).
### Changed
- Brute-force lockout is now keyed by login+IP, with separate caps for distributed attacks and password spraying.
- Argon2id lowered to OWASP parameters (19 MiB), max 3 concurrent hashes, transparent rehash on login.
- Uploads are streamed to disk, size limits applied early, file names sanitized.
- Session cookie is `Secure` automatically on HTTPS; CSRF token compared in constant time; generic error message for unexpected failures; API docs disabled by default (`BAM_DOCS=0`).

## [2.2.0] — Apple "Liquid Glass"
### Changed
- Neutral Apple-style palette (graphite, charcoal, ice, silver, one soft steel-blue accent); dark theme first.
- Glass material with specular highlight, thin Fresnel edge and soft bottom glow; Apple easing; hover/press interactions using only `transform` / `opacity`.
- SVG refraction under top/bottom bars on high-tier Chromium.
### Added
- Adaptive quality (`js/quality.js`): `q-high` / `q-mid` / `q-low` chosen from device memory, cores, network, reduced motion and measured frame time; low tier disables blur, shadows and animations. Manual override via `localStorage.bam_q` and `bam_q_lock`.
- `content-visibility` for off-screen landing sections.

## [2.1.0] — Dark by default, pastel palette, mobile menu
### Changed
- Dark theme is the default (shared between landing and app).
- Mobile: hamburger button removed; the menu opens from the bottom "More" tab as a large bottom sheet; duplicate "Profile" entry removed; larger fields and buttons.
- Blur removed from cards; automatic lite mode on weak devices and slow networks.

## [2.0.0] — iOS glass redesign
### Changed
- New glass design system (`css/tokens.css`, `glass.css`) shared by the landing page and the app; desktop sidebar, mobile bottom bar.
### Added
- Phosphor icons (MIT) replace emoji everywhere (`js/icons.js`); external Google Fonts removed.

## [1.4.1] — Student online status
### Added
- Telegram-style online indicator and "last seen" between students (with a privacy switch; staff always see it).

## [1.4.0] — Usage statistics
### Added
- **System → Statistics** (Founder, Developer): live online users, daily / weekly / monthly activity, per-date report, devices, hourly chart, top users.
- Online / last-activity columns in user lists and teacher group lists.

## [1.3.2]
### Fixed
- Blocking / activating / deleting an account failed with a validation error because two `StatusIn` models shared a name in the founder router.

## [1.3.1] — Blocked-account screen
### Changed
- Blocked students/teachers can sign in but only see a "blocked" screen and the Help page; the server enforces this (`account_blocked`, 403).

## [1.3.0] — Assignment center
### Added
- "Groups" column for lessons, materials and tests; bulk assign / revoke many items to many groups; bulk test assignment with revoke; notifications sent once per group.

## [1.2.0] — Speed and lightness
### Changed
- Role-specific script bundles, parallel script loading, SQLite connection pool, single-query teacher group lists (300 ms → 13 ms at 400 students), short-lived client list cache, lite mode for weak devices, nginx static serving and gzip.

## [1.1.1]
### Fixed
- Every request returned 500 on newer FastAPI because of internal telemetry; telemetry is now bypassed.

## [1.1.0] — `data/` folder
### Added
- All mutable data (database, uploads, backups) moved to a separate `data/` folder; automatic migration of old layouts; `barkamol-export` / `barkamol-import`.
- Teacher tools: clickable top-mistake questions, "Solve tests" together with students, time-spent statistics.
### Changed
- UI role names: Developer → "Dasturchi", Founder → "Boshqaruvchi".

## [1.0.0] — Production-ready
### Added
- Full Linux deployment guide, one-command `install.sh` including nginx and Let's Encrypt, caching, quiet logging, systemd hardening.

## [1.0.0-rc14] — Profiles, friends, medals
### Added
- Student profiles, friend requests, 14 medals with 8+ levels (configurable by the Developer), privacy controls.

## [1.0.0-rc13] — Battle
### Added
- Multiplayer quiz with lobby, Accuracy and Kahoot scoring, hidden results until everyone finishes, inactivity handling, history and podium.

## [1.0.0-rc12] — Exam profiles and student UI
### Changed
- One-click publish / hide / archive / copy for exam profiles; templates and statistics; level and streak on the student dashboard; compact mobile layout.

## [1.0.0-rc11] — Cache busting
### Fixed
- Stale JS/CSS after updates: static files use `no-cache` and versioned URLs.

## [1.0.0-rc10] — Help page, popups, deploy scripts
### Added
- Help section (editable by Developer only), popup messages, `install.sh` / `update.sh` / `rollback.sh` with automatic rollback.

## [1.0.0-rc9] — Finance rework
### Changed
- Simplified finance for founders: take payment, record expense, overview charts, debtors, receipts, CSV exports.

## [1.0.0-rc8] — 2026 question bank
### Added
- Import of 139 tickets / 1351 questions from a text source (the source file is no longer bundled as of 2.4.0); image-dependent questions are flagged and excluded from random pools until images are attached.

## [1.0.0-rc7 … rc1]
### Added
- Notion-style block editor, exam simulator, new XP and ranking system, profile page with avatar, rich text, landing page, Developer role and trash bin, media uploads (images, GIF, video, PDF), materials, References v2 learning features, CLI tools and load-test script.

## [0.1.0]
### Added
- First working version: accounts, single active session, practice / exam, teacher and founder panels, finance, audit log.

[2.6.1]: ../../compare/v2.6.0...v2.6.1
[2.6.0]: ../../compare/v2.5.0...v2.6.0
[2.5.0]: ../../compare/v2.4.0...v2.5.0
[2.4.0]: ../../compare/v2.3.1...v2.4.0
[2.3.1]: ../../compare/v2.3.0...v2.3.1
[2.3.0]: ../../releases/tag/v2.3.0
[2.12.3]: ../../compare/v2.12.2...v2.12.3
