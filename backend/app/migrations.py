"""Raqamlangan migratsiyalar (T-12). Har bir migratsiya bir marta, tranzaksiyada bajariladi va `schema_version` jadvaliga yoziladi.
Yangi o'zgarish = yangi raqam qo'shish (eskisini hech qachon o'zgartirmang). Jadvallar AKKAUNT bazasida (main) yaratiladi."""
from .db import utcnow

MIGRATIONS: list[tuple[int, str, str]] = [
    (2, "teacher_notes", """
CREATE TABLE IF NOT EXISTS teacher_notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL,
  author_id INTEGER NOT NULL,
  body TEXT NOT NULL,
  pinned INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_teacher_notes_student ON teacher_notes(student_id, created_at);
"""),
    (3, "question_reports", """
CREATE TABLE IF NOT EXISTS question_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL,
  reporter_id INTEGER NOT NULL,
  reason TEXT NOT NULL CHECK (reason IN ('wrong_answer','unclear','image','typo','other')),
  comment TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved','dismissed')),
  handled_by INTEGER,
  handled_at TEXT,
  resolution TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_qreports_status ON question_reports(status, created_at);
CREATE INDEX IF NOT EXISTS ix_qreports_question ON question_reports(question_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_qreports_open ON question_reports(question_id, reporter_id) WHERE status='open';
"""),
    (4, "state_exams", """
CREATE TABLE IF NOT EXISTS state_exams (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL,
  exam_date TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'theory' CHECK (kind IN ('theory','practice')),
  result TEXT NOT NULL CHECK (result IN ('passed','failed','absent')),
  attempt_no INTEGER NOT NULL DEFAULT 1,
  score INTEGER,
  note TEXT,
  recorded_by INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_state_exams_student ON state_exams(student_id, exam_date);
CREATE INDEX IF NOT EXISTS ix_state_exams_date ON state_exams(exam_date);
"""),
    (5, "reminder_log", """
CREATE TABLE IF NOT EXISTS reminder_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  sent_at TEXT NOT NULL,
  UNIQUE (user_id, kind, ref)
);
"""),
    (6, "lesson_times", """
CREATE TABLE IF NOT EXISTS group_schedule (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_id INTEGER NOT NULL,
  weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  start_time TEXT NOT NULL,
  note TEXT,
  UNIQUE (group_id, weekday, start_time)
);
"""),
]
MIGRATIONS.append((7, "sign_cards", """
CREATE TABLE IF NOT EXISTS sign_cards (
  student_id INTEGER NOT NULL,
  sign_id INTEGER NOT NULL,
  box INTEGER NOT NULL DEFAULT 0,
  seen INTEGER NOT NULL DEFAULT 0,
  known INTEGER NOT NULL DEFAULT 0,
  next_at TEXT,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (student_id, sign_id)
)
"""))
MIGRATIONS.append((8, "notification_kind", "ALTER TABLE notifications ADD COLUMN kind TEXT"))
BASELINE = (1, "baseline_2_10")


def current_version(conn) -> int:
    try:
        return conn.execute("SELECT COALESCE(MAX(version),0) FROM schema_version").fetchone()[0]
    except Exception:
        return 0


def run(conn) -> list[int]:
    """Bajarilmagan migratsiyalarni ketma-ket bajaradi; bajarilganlar ro'yxatini qaytaradi."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
    done = {r[0] for r in conn.execute("SELECT version FROM schema_version")}
    if BASELINE[0] not in done:          # mavjud (2.10 va undan eski) bazalar shu nuqtadan boshlanadi
        conn.execute("INSERT INTO schema_version(version,name,applied_at) VALUES (?,?,?)", (*BASELINE, utcnow()))
    applied = []
    for version, name, sql in sorted(MIGRATIONS):
        if version in done:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            for stmt in _split(sql):
                conn.execute(stmt)
            conn.execute("INSERT INTO schema_version(version,name,applied_at) VALUES (?,?,?)", (version, name, utcnow()))
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
        applied.append(version)
    return applied


def _split(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]
