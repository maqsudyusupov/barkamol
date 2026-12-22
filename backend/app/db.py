"""SQLite qatlami: WAL, foreign key, tranzaksiyalar va schema (spetsifikatsiya 4.3, 5-bo'lim)."""
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


def utcnow() -> str:
    """ISO 8601 UTC, leksikografik taqqoslash uchun bir xil format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


_layout_done: set[str] = set()


# ---- Ikki baza: AKKAUNT bazasi (main: foydalanuvchilar, o'quvchilar, moliya, urinishlar, tarix) va KONTENT bazasi (`content`:
# savollar, testlar, biletlar, darslar, materiallar, yo'l belgilari, media ro'yxati). Kontent bazasi ATTACH qilinadi, shuning uchun
# servis kodidagi so'rovlar (JOIN lar ham) o'zgarishsiz ishlaydi: jadval nomlari ikki bazada takrorlanmaydi.
CONTENT_TABLES = frozenset({
    "question_categories", "questions", "test_collections", "test_questions", "exam_profiles",
    "lessons", "materials", "ticket_sets", "ticket_questions", "road_signs", "road_sign_questions",
    "media_assets", "media_links", "help_page",
})

_REF_RE = re.compile(r"\s+REFERENCES\s+(\w+)\s*\(\s*\w+\s*\)(?:\s+ON\s+(?:DELETE|UPDATE)\s+(?:CASCADE|SET\s+NULL|RESTRICT|NO\s+ACTION))*", re.I)


SCHEMA_OPS = """
CREATE TABLE IF NOT EXISTS error_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  request_id TEXT,
  kind TEXT NOT NULL,
  method TEXT,
  path TEXT,
  user_id INTEGER,
  message TEXT NOT NULL,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_error_log_at ON error_log(at);
CREATE TABLE IF NOT EXISTS telegram_links (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  chat_id TEXT NOT NULL UNIQUE,
  reminders INTEGER NOT NULL DEFAULT 1,
  linked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS telegram_link_codes (
  code TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  expires_at TEXT NOT NULL
);
"""


def _side(table: str) -> str:
    return "content" if table in CONTENT_TABLES else "main"


def _strip_cross_refs(sql: str, side: str) -> str:
    """Boshqa bazadagi jadvalga FOREIGN KEY (SQLite bazalar orasida ishlamaydi) olib tashlanadi; mantiqiy bog'lanish qoladi."""
    return _REF_RE.sub(lambda m: "" if _side(m.group(1)) != side else m.group(0), sql)


def _route(script: str) -> str:
    """Schema matnini ikki bazaga yo'naltiradi: kontent jadvallariga `content.` old qo'shimchasi, bazalararo FK olib tashlanadi."""
    script = re.sub(r"--[^\n]*", "", script)
    out = []
    for stmt in script.split(";"):
        st = stmt.strip()
        if not st:
            continue
        m = re.match(r"(CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+)(\w+)", st, re.I)
        mi = re.match(r"(CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+)(\w+)(\s+ON\s+)(\w+)", st, re.I)
        if m:
            side = _side(m.group(2))
            st = _strip_cross_refs(st, side)
            if side == "content":
                st = m.group(1) + "content." + st[len(m.group(1)):]
        elif mi:
            if _side(mi.group(4)) == "content":
                st = mi.group(1) + "content." + st[len(mi.group(1)):]
        else:
            raise RuntimeError(f"Schema: noma'lum ibora: {st[:60]}")
        out.append(st + ";")
    return "\n".join(out)


def connect(path: str) -> sqlite3.Connection:
    from .config import DEFAULT_DB, content_path_for
    cpath = content_path_for(path)
    if path != ":memory:" and path not in _layout_done:      # papka tekshiruvi/ko'chirish faqat bir marta (har so'rovda disk so'rovi kerak emas)
        from .config import ensure_data_layout
        if os.path.abspath(path) == DEFAULT_DB:
            ensure_data_layout()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        os.makedirs(os.path.dirname(os.path.abspath(cpath)), exist_ok=True)
        _layout_done.add(path)
    conn = sqlite3.connect(path, isolation_level=None, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("ATTACH DATABASE ? AS content", (cpath,))
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA content.journal_mode=WAL")
    conn.execute("PRAGMA content.synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA cache_size=-4000")       # ~4 MB sahifa keshi (ulanishlar puli bor: jami ~32 MB)
    conn.execute("PRAGMA mmap_size=134217728")    # 128 MB gacha xotiraga xaritalash (o'qish tezroq)
    return conn


# ---- Ulanishlar puli: har so'rovda yangi ulanish (sxemani qayta o'qish + PRAGMA'lar) o'rniga tayyor ulanish olinadi.
# Ayniqsa Windows va sekin disklarda sezilarli tezlashadi. Ulanish bir vaqtda faqat bitta so'rovda ishlatiladi.
import queue as _queue

_POOL_SIZE = 8
_pools: dict[str, "_queue.LifoQueue"] = {}


def acquire(path: str) -> sqlite3.Connection:
    q = _pools.setdefault(path, _queue.LifoQueue(_POOL_SIZE))
    try:
        return q.get_nowait()
    except _queue.Empty:
        return connect(path)


def release(path: str, conn: sqlite3.Connection) -> None:
    try:
        if conn.in_transaction:           # yarim qolgan tranzaksiya keyingi so'rovga o'tib ketmasin
            conn.execute("ROLLBACK")
        _pools.setdefault(path, _queue.LifoQueue(_POOL_SIZE)).put_nowait(conn)
    except Exception:                      # pul to'la yoki ulanish yaroqsiz: yopamiz
        try:
            conn.close()
        except Exception:
            pass


@contextmanager
def tx(conn: sqlite3.Connection):
    """Qisqa yozuv tranzaksiyasi (BEGIN IMMEDIATE — lock mojarolarini erta aniqlaydi)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('student','teacher','founder','developer')),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','blocked','archived')),
  must_change_password INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS branches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  address TEXT,
  phone TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS students (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL,
  phone TEXT,
  birth_date TEXT NOT NULL,
  course_start_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS teachers (
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL,
  phone TEXT,
  birth_date TEXT NOT NULL,
  specialization TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  duration_days INTEGER NOT NULL CHECK (duration_days > 0),
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  branch_id INTEGER NOT NULL REFERENCES branches(id),
  course_id INTEGER REFERENCES courses(id),
  name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS group_members (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_id INTEGER NOT NULL REFERENCES groups(id),
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  joined_at TEXT NOT NULL,
  left_at TEXT
);

CREATE TABLE IF NOT EXISTS teacher_groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  teacher_id INTEGER NOT NULL REFERENCES teachers(user_id),
  group_id INTEGER NOT NULL REFERENCES groups(id),
  assigned_at TEXT NOT NULL,
  ended_at TEXT
);

-- 'Har bir akkaunt uchun faqat bitta faol sessiya' (v2.1, 2-bo'lim):
-- partial UNIQUE indeks parallel loginlarda ham faqat bittasini o'tkazadi.
CREATE TABLE IF NOT EXISTS user_sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  token_hash TEXT NOT NULL UNIQUE,
  csrf_token TEXT NOT NULL,
  created_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  revoke_reason TEXT,
  ip_hash TEXT,
  user_agent TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_active_session
  ON user_sessions(user_id) WHERE revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS login_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL COLLATE NOCASE,
  ip_hash TEXT,
  success INTEGER NOT NULL,
  attempted_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_login_attempts ON login_attempts(username, attempted_at);
CREATE INDEX IF NOT EXISTS ix_login_attempts_ip ON login_attempts(ip_hash, attempted_at);

CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER REFERENCES users(id),
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT,
  before_data TEXT,
  after_data TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_logs(created_at);

-- Imtihon profili: qiymatlar kodda qotirilmaydi; rasmiy manba bilan
-- tasdiqlanmaguncha 'published' bo'la olmaydi (v2.1, 1.3-band).
CREATE TABLE IF NOT EXISTS exam_profiles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'exam' CHECK (mode IN ('exam','practice')),
  question_count INTEGER NOT NULL CHECK (question_count > 0),
  duration_seconds INTEGER NOT NULL CHECK (duration_seconds > 0),
  pass_threshold INTEGER NOT NULL CHECK (pass_threshold >= 0),
  allowed_errors INTEGER,
  selection_rules TEXT NOT NULL DEFAULT '{}',
  feedback_policy TEXT NOT NULL DEFAULT 'after_submit'
    CHECK (feedback_policy IN ('immediate','after_submit')),
  version INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','archived')),
  source_verified INTEGER NOT NULL DEFAULT 0,
  source_note TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS system_settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  updated_by INTEGER REFERENCES users(id)
);

-- ===== Kurslar, yozilish =====
CREATE TABLE IF NOT EXISTS course_prices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  course_id INTEGER NOT NULL REFERENCES courses(id),
  branch_id INTEGER REFERENCES branches(id),          -- NULL = barcha filiallar uchun
  price_uzs INTEGER NOT NULL CHECK (price_uzs >= 0),
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS enrollments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  course_id INTEGER NOT NULL REFERENCES courses(id),
  branch_id INTEGER NOT NULL REFERENCES branches(id),
  group_id INTEGER REFERENCES groups(id),
  start_date TEXT NOT NULL,
  end_date TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','completed','cancelled')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_enroll_student ON enrollments(student_id, status);

CREATE TABLE IF NOT EXISTS student_branch_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  old_branch_id INTEGER, new_branch_id INTEGER NOT NULL,
  changed_by INTEGER REFERENCES users(id),
  changed_at TEXT NOT NULL
);

-- ===== Kontent: savollar, testlar, darslar =====
CREATE TABLE IF NOT EXISTS question_categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  parent_id INTEGER REFERENCES question_categories(id),
  status TEXT NOT NULL DEFAULT 'active'
);

-- content: JSON {"text","options":[{"key","text"}],"correct":[keys],"explanation","media"}
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category_id INTEGER REFERENCES question_categories(id),
  content TEXT NOT NULL,
  search_text TEXT NOT NULL,
  difficulty INTEGER NOT NULL DEFAULT 1 CHECK (difficulty BETWEEN 1 AND 3),
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','pending','published','archived')),
  version INTEGER NOT NULL DEFAULT 1,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_questions_status ON questions(status, category_id);

CREATE TABLE IF NOT EXISTS test_collections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  description TEXT,
  category_id INTEGER REFERENCES question_categories(id),
  mode TEXT NOT NULL DEFAULT 'practice' CHECK (mode IN ('practice','exam')),
  time_limit_seconds INTEGER,
  shuffle_options INTEGER NOT NULL DEFAULT 1,
  is_public INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','pending','published','archived')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS test_questions (
  test_id INTEGER NOT NULL REFERENCES test_collections(id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  position INTEGER NOT NULL,
  PRIMARY KEY (test_id, question_id)
);

CREATE TABLE IF NOT EXISTS test_assignments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES test_collections(id),
  target_type TEXT NOT NULL CHECK (target_type IN ('group','student')),
  target_id INTEGER NOT NULL,
  start_at TEXT NOT NULL,
  deadline_at TEXT NOT NULL,
  attempts_limit INTEGER NOT NULL DEFAULT 1 CHECK (attempts_limit >= 1),
  pass_percent INTEGER NOT NULL DEFAULT 60 CHECK (pass_percent BETWEEN 1 AND 100),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category TEXT,
  title TEXT NOT NULL,
  description TEXT,
  body TEXT NOT NULL,
  media_path TEXT,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','pending','published','archived')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lesson_assignments (
  lesson_id INTEGER NOT NULL REFERENCES lessons(id),
  group_id INTEGER NOT NULL REFERENCES groups(id),
  PRIMARY KEY (lesson_id, group_id)
);
CREATE TABLE IF NOT EXISTS lesson_progress (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  lesson_id INTEGER NOT NULL REFERENCES lessons(id),
  completed_at TEXT NOT NULL,
  PRIMARY KEY (student_id, lesson_id)
);

-- ===== Imtihon urinishlari (savol/variant/tartib urinishga muzlatiladi) =====
CREATE TABLE IF NOT EXISTS test_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  kind TEXT NOT NULL CHECK (kind IN ('exam','practice','assignment')),
  exam_profile_id INTEGER REFERENCES exam_profiles(id),
  profile_version INTEGER,
  test_id INTEGER REFERENCES test_collections(id),
  assignment_id INTEGER REFERENCES test_assignments(id),
  feedback_policy TEXT NOT NULL CHECK (feedback_policy IN ('immediate','after_submit')),
  status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress','scored')),
  end_reason TEXT CHECK (end_reason IN ('submitted','time_expired')),
  started_at TEXT NOT NULL,
  deadline_at TEXT,
  submitted_at TEXT,
  pass_score INTEGER,
  score INTEGER,
  total INTEGER NOT NULL,
  passed INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_attempt_in_progress
  ON test_attempts(student_id) WHERE status = 'in_progress';
CREATE INDEX IF NOT EXISTS ix_attempts_student ON test_attempts(student_id, status, started_at);

CREATE TABLE IF NOT EXISTS attempt_questions (
  attempt_id INTEGER NOT NULL REFERENCES test_attempts(id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  order_number INTEGER NOT NULL,
  question_version INTEGER NOT NULL,
  content TEXT NOT NULL,                 -- muzlatilgan nusxa (tartiblangan variantlar + to'g'ri javob)
  flagged INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (attempt_id, question_id)
);
CREATE TABLE IF NOT EXISTS attempt_answers (
  attempt_id INTEGER NOT NULL REFERENCES test_attempts(id),
  question_id INTEGER NOT NULL,
  selected TEXT NOT NULL,                -- JSON ro'yxat: tanlangan variant kalitlari
  is_correct INTEGER NOT NULL,           -- faqat server hisoblaydi
  answered_at TEXT NOT NULL,
  response_time_ms INTEGER,
  PRIMARY KEY (attempt_id, question_id)
);

-- ===== Davomat, xabarlar =====
CREATE TABLE IF NOT EXISTS attendance (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  group_id INTEGER NOT NULL REFERENCES groups(id),
  lesson_date TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('present','absent','late','excused')),
  note TEXT,
  marked_by INTEGER REFERENCES users(id),
  marked_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (student_id, group_id, lesson_date)
);
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  title TEXT NOT NULL,
  body TEXT,
  is_read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_notif_user ON notifications(user_id, is_read, id);
CREATE TABLE IF NOT EXISTS announcements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  branch_id INTEGER REFERENCES branches(id),
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  published_by INTEGER REFERENCES users(id),
  published_at TEXT NOT NULL
);

-- ===== Moliya (butun UZS; yozuvlar o'chirilmaydi, reversal orqali tuzatiladi) =====
CREATE TABLE IF NOT EXISTS student_contracts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  enrollment_id INTEGER NOT NULL UNIQUE REFERENCES enrollments(id),
  contract_number TEXT UNIQUE,
  total_amount_uzs INTEGER NOT NULL CHECK (total_amount_uzs >= 0),   -- shartnoma tuzilgan paytdagi narx (muzlatilgan)
  discount_uzs INTEGER NOT NULL DEFAULT 0 CHECK (discount_uzs >= 0),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  contract_id INTEGER NOT NULL REFERENCES student_contracts(id),
  amount_uzs INTEGER NOT NULL CHECK (amount_uzs > 0),
  method TEXT NOT NULL CHECK (method IN ('cash','bank_transfer','other')),
  received_date TEXT NOT NULL,
  received_by INTEGER NOT NULL REFERENCES users(id),
  receipt_no TEXT,
  note TEXT,
  idempotency_key TEXT UNIQUE,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_payments_contract ON payments(contract_id);
CREATE TABLE IF NOT EXISTS payment_reversals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  payment_id INTEGER NOT NULL REFERENCES payments(id),
  amount_uzs INTEGER NOT NULL CHECK (amount_uzs > 0),
  reason TEXT NOT NULL,
  reversed_date TEXT NOT NULL,
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS expenses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  branch_id INTEGER NOT NULL REFERENCES branches(id),
  amount_uzs INTEGER NOT NULL CHECK (amount_uzs > 0),
  category TEXT NOT NULL,
  expense_date TEXT NOT NULL,
  note TEXT,
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL
);
-- ===== Media (rasm/GIF/video/PDF) va biriktirishlar =====
CREATE TABLE IF NOT EXISTS media_assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filename TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('image','gif','video','pdf')),
  mime TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  checksum TEXT NOT NULL,
  path TEXT NOT NULL,
  alt_text TEXT,
  source TEXT,
  license TEXT,
  uploaded_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_media_checksum ON media_assets(checksum);
CREATE TABLE IF NOT EXISTS media_links (
  owner_type TEXT NOT NULL CHECK (owner_type IN ('lesson','material','announcement')),
  owner_id INTEGER NOT NULL,
  media_id INTEGER NOT NULL REFERENCES media_assets(id),
  position INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (owner_type, owner_id, media_id)
);

-- ===== Materiallar (konspekt, PDF, video, rasm to'plamlari) =====
CREATE TABLE IF NOT EXISTS materials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category TEXT,
  title TEXT NOT NULL,
  description TEXT,
  body TEXT,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','pending','published','archived')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS material_assignments (
  material_id INTEGER NOT NULL REFERENCES materials(id),
  group_id INTEGER NOT NULL REFERENCES groups(id),
  PRIMARY KEY (material_id, group_id)
);
-- ===== O'quv tajribasi (REF-01..REF-11): biletlar, xatolar ro'yxati, faollik, maqsadlar, yo'l belgilari =====
CREATE TABLE IF NOT EXISTS ticket_sets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  category TEXT,
  version INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','pending','published','archived')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_questions (
  ticket_id INTEGER NOT NULL REFERENCES ticket_sets(id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  order_number INTEGER NOT NULL,
  PRIMARY KEY (ticket_id, question_id)
);
CREATE TABLE IF NOT EXISTS xp_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  kind TEXT NOT NULL,
  points INTEGER NOT NULL,
  ref_id INTEGER NOT NULL DEFAULT 0,
  day TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_xp_once ON xp_events(student_id, kind, ref_id, day);
CREATE INDEX IF NOT EXISTS ix_xp_day ON xp_events(day, student_id);
CREATE TABLE IF NOT EXISTS student_mistakes (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  first_wrong_at TEXT NOT NULL,
  last_wrong_at TEXT NOT NULL,
  wrong_count INTEGER NOT NULL DEFAULT 1,
  consecutive_correct INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','mastered')),
  PRIMARY KEY (student_id, question_id)
);
CREATE INDEX IF NOT EXISTS ix_mistakes_status ON student_mistakes(student_id, status);
CREATE TABLE IF NOT EXISTS student_learning_goals (
  student_id INTEGER PRIMARY KEY REFERENCES students(user_id),
  daily_target INTEGER NOT NULL DEFAULT 10,
  weekly_target INTEGER NOT NULL DEFAULT 70,
  reminder_enabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS student_bookmarks (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  note TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (student_id, question_id)
);
CREATE TABLE IF NOT EXISTS student_activity_daily (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  activity_date TEXT NOT NULL,
  answered_count INTEGER NOT NULL DEFAULT 0,
  correct_count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (student_id, activity_date)
);
CREATE TABLE IF NOT EXISTS question_attempt_stats (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  attempts INTEGER NOT NULL DEFAULT 0,
  correct_count INTEGER NOT NULL DEFAULT 0,
  last_answered_at TEXT,
  PRIMARY KEY (student_id, question_id)
);
CREATE TABLE IF NOT EXISTS road_signs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_name TEXT NOT NULL,
  code TEXT,
  name TEXT NOT NULL,
  meaning TEXT NOT NULL,
  usage_note TEXT,
  similar_ids TEXT NOT NULL DEFAULT '[]',
  media_id INTEGER REFERENCES media_assets(id),
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','archived')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS road_sign_questions (
  sign_id INTEGER NOT NULL REFERENCES road_signs(id),
  question_id INTEGER NOT NULL REFERENCES questions(id),
  PRIMARY KEY (sign_id, question_id)
);
"""


TRASH_TABLES = ("questions", "test_collections", "lessons", "materials", "ticket_sets", "road_signs", "branches", "courses", "groups")


def _migrate_user_roles(conn) -> None:
    """Eski bazalarda users.role CHECK'i 'developer'ni o'z ichiga olmaydi: jadvalni qayta quramiz (ma'lumotlar saqlanadi)."""
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()[0]
    if "'developer'" in sql:
        return
    new_sql = sql.replace("'student','teacher','founder'", "'student','teacher','founder','developer'")
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DROP TABLE IF EXISTS users_new")
        conn.execute(new_sql.replace("CREATE TABLE users", "CREATE TABLE users_new", 1).replace('CREATE TABLE "users"', "CREATE TABLE users_new", 1))
        conn.execute("INSERT INTO users_new SELECT * FROM users")
        conn.execute("DROP TABLE users")
        conn.execute("ALTER TABLE users_new RENAME TO users")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys=ON")


def _add_column(conn, table: str, column: str, ddl: str) -> None:
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


SCHEMA_V9 = """
CREATE TABLE IF NOT EXISTS help_page (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  telegram TEXT NOT NULL DEFAULT '',
  about TEXT NOT NULL DEFAULT '',
  blocks TEXT,
  updated_at TEXT NOT NULL,
  updated_by INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS popups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  body TEXT NOT NULL DEFAULT '',
  media_id INTEGER REFERENCES media_assets(id),
  link_label TEXT, link_url TEXT,
  roles TEXT NOT NULL,
  frequency TEXT NOT NULL CHECK (frequency IN ('once','always')),
  is_active INTEGER NOT NULL DEFAULT 1,
  starts_on TEXT, ends_on TEXT,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS popup_seen (
  popup_id INTEGER NOT NULL REFERENCES popups(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  seen_at TEXT NOT NULL,
  PRIMARY KEY (popup_id, user_id)
);
CREATE TABLE IF NOT EXISTS version_history (
  version TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL
);
"""


SCHEMA_BATTLE = """
CREATE TABLE IF NOT EXISTS battles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  creator_id INTEGER NOT NULL REFERENCES users(id),
  source TEXT NOT NULL DEFAULT 'bank' CHECK (source IN ('bank','test')),
  category_ids TEXT,
  test_id INTEGER REFERENCES test_collections(id),
  question_count INTEGER NOT NULL,
  timed INTEGER NOT NULL DEFAULT 0,
  game_mode TEXT NOT NULL CHECK (game_mode IN ('accuracy','kahoot')),
  max_players INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'lobby' CHECK (status IN ('lobby','active','finished','cancelled')),
  end_reason TEXT,
  created_at TEXT NOT NULL,
  started_at TEXT, go_at TEXT, deadline_at TEXT, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_battles_status ON battles(status, id);
CREATE TABLE IF NOT EXISTS battle_participants (
  battle_id INTEGER NOT NULL REFERENCES battles(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'joined' CHECK (status IN ('joined','playing','finished','dropped','left')),
  active INTEGER NOT NULL DEFAULT 1,
  joined_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  finished_at TEXT,
  q_no INTEGER NOT NULL DEFAULT 0,
  q_served_at TEXT,
  PRIMARY KEY (battle_id, student_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_battle_one_active ON battle_participants(student_id) WHERE active=1;
CREATE TABLE IF NOT EXISTS battle_questions (
  battle_id INTEGER NOT NULL REFERENCES battles(id) ON DELETE CASCADE,
  order_number INTEGER NOT NULL,
  question_id INTEGER NOT NULL REFERENCES questions(id),
  content TEXT NOT NULL,
  PRIMARY KEY (battle_id, order_number)
);
CREATE TABLE IF NOT EXISTS battle_answers (
  battle_id INTEGER NOT NULL REFERENCES battles(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id),
  order_number INTEGER NOT NULL,
  selected TEXT NOT NULL,
  is_correct INTEGER NOT NULL,
  points INTEGER NOT NULL DEFAULT 0,
  response_ms INTEGER NOT NULL DEFAULT 0,
  answered_at TEXT NOT NULL,
  PRIMARY KEY (battle_id, student_id, order_number)
);
CREATE TABLE IF NOT EXISTS battle_results (
  battle_id INTEGER NOT NULL REFERENCES battles(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES users(id),
  rank INTEGER,
  correct INTEGER NOT NULL DEFAULT 0,
  wrong INTEGER NOT NULL DEFAULT 0,
  unanswered INTEGER NOT NULL DEFAULT 0,
  score INTEGER NOT NULL DEFAULT 0,
  total_ms INTEGER NOT NULL DEFAULT 0,
  reason TEXT,
  finished_at TEXT NOT NULL,
  PRIMARY KEY (battle_id, student_id)
);
CREATE INDEX IF NOT EXISTS ix_battle_results_student ON battle_results(student_id, finished_at);
"""


SCHEMA_SOCIAL = """
-- Medallar: sozlama (Dasturchi), olingan darajalar tarixi, bir martalik hodisalar (masalan Top-10 haftalari)
CREATE TABLE IF NOT EXISTS medal_config (
  code TEXT PRIMARY KEY,
  enabled INTEGER NOT NULL DEFAULT 1,
  thresholds TEXT,          -- JSON [son, ...]; NULL = standart
  params TEXT,              -- JSON {nom: qiymat}; NULL = standart
  updated_by INTEGER REFERENCES users(id),
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS student_medals (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  code TEXT NOT NULL,
  level INTEGER NOT NULL,
  value_at_award INTEGER NOT NULL DEFAULT 0,
  awarded_at TEXT NOT NULL,
  PRIMARY KEY (student_id, code, level)
);
CREATE INDEX IF NOT EXISTS ix_student_medals_time ON student_medals(student_id, awarded_at);
CREATE TABLE IF NOT EXISTS medal_events (
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (student_id, kind, ref)
);
CREATE TABLE IF NOT EXISTS medal_init (
  student_id INTEGER PRIMARY KEY REFERENCES students(user_id),
  created_at TEXT NOT NULL
);
-- Do'stlik: pair_a < pair_b (juft bitta qator), requester_id — so'rov yuborgan
CREATE TABLE IF NOT EXISTS friendships (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pair_a INTEGER NOT NULL REFERENCES users(id),
  pair_b INTEGER NOT NULL REFERENCES users(id),
  requester_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','accepted','declined')),
  created_at TEXT NOT NULL,
  responded_at TEXT,
  CHECK (pair_a < pair_b),
  UNIQUE (pair_a, pair_b)
);
CREATE INDEX IF NOT EXISTS ix_friend_a ON friendships(pair_a, status);
CREATE INDEX IF NOT EXISTS ix_friend_b ON friendships(pair_b, status);
"""


SCHEMA_USAGE = """
CREATE TABLE IF NOT EXISTS usage_daily (
  day TEXT NOT NULL,                 -- Toshkent sanasi YYYY-MM-DD
  user_id INTEGER NOT NULL REFERENCES users(id),
  first_at TEXT NOT NULL,
  last_at TEXT NOT NULL,
  minutes INTEGER NOT NULL DEFAULT 0,   -- faol daqiqalar (har ~1 daqiqada bitta belgi)
  logins INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, user_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS usage_hours (
  day TEXT NOT NULL, hour INTEGER NOT NULL, user_id INTEGER NOT NULL,
  PRIMARY KEY (day, hour, user_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_usage_user ON usage_daily(user_id, day);
"""


def _legacy_split(conn: sqlite3.Connection) -> None:
    """2.8.x va eski bitta bazadan: kontent jadvallari `content` bazasiga ko'chiriladi, akkaunt bazasidan olib tashlanadi,
    bazalararo FOREIGN KEY lar olib tashlanadi. Boshlashdan oldin to'liq zaxira nusxa yoziladi. Bir martalik va qayta ishga tushirishga chidamli."""
    main_tables = {r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
    moving = sorted(CONTENT_TABLES & main_tables)
    if not moving:
        return
    row = conn.execute("PRAGMA database_list").fetchall()
    main_file = next((r[2] for r in row if r[1] == "main"), "")
    if main_file:   # zaxira: <baza>.pre-split.bak
        bak = main_file + ".pre-split.bak"
        if not os.path.exists(bak):
            dst = sqlite3.connect(bak)
            try:
                conn.backup(dst)
            finally:
                dst.close()
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        for t in moving:
            sql = conn.execute("SELECT sql FROM main.sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()[0]
            sql = _strip_cross_refs(sql, "content")
            sql = re.sub(r'^CREATE\s+TABLE\s+"?(\w+)"?', lambda m: f"CREATE TABLE IF NOT EXISTS content.{m.group(1)}", sql, count=1, flags=re.I)
            idx = [r[0] for r in conn.execute("SELECT sql FROM main.sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (t,))]
            seq = conn.execute("SELECT seq FROM main.sqlite_sequence WHERE name=?", (t,)).fetchone() if "sqlite_sequence" in {
                r[0] for r in conn.execute("SELECT name FROM main.sqlite_master")} else None
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(sql)
                have = conn.execute(f"SELECT COUNT(*) FROM content.{t}").fetchone()[0]
                if not have:
                    cols = ",".join(r[1] for r in conn.execute(f"PRAGMA main.table_info({t})"))
                    conn.execute(f"INSERT INTO content.{t}({cols}) SELECT {cols} FROM main.{t}")
                for isql in idx:
                    isql = re.sub(r"^(CREATE\s+(?:UNIQUE\s+)?INDEX)\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)", r"\1 IF NOT EXISTS content.\2", isql, count=1, flags=re.I)
                    conn.execute(isql)
                if seq:
                    conn.execute("UPDATE content.sqlite_sequence SET seq=MAX(seq,?) WHERE name=?", (seq[0], t))
                conn.execute(f"DROP TABLE main.{t}")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        # akkaunt jadvallaridagi kontentga FOREIGN KEY lar: jadvalni FK siz qayta quramiz (ma'lumot saqlanadi)
        for (t,) in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            if not any(r[2] in CONTENT_TABLES for r in conn.execute(f"PRAGMA main.foreign_key_list({t})")):
                continue
            sql = conn.execute("SELECT sql FROM main.sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()[0]
            new_sql = _strip_cross_refs(sql, "main")
            new_sql = re.sub(r'^CREATE\s+TABLE\s+"?(\w+)"?', f"CREATE TABLE {t}__new", new_sql, count=1, flags=re.I)
            idx = [r[0] for r in conn.execute("SELECT sql FROM main.sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (t,))]
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(f"DROP TABLE IF EXISTS {t}__new")
                conn.execute(new_sql)
                conn.execute(f"INSERT INTO {t}__new SELECT * FROM {t}")
                conn.execute(f"DROP TABLE {t}")
                conn.execute(f"ALTER TABLE {t}__new RENAME TO {t}")
                for isql in idx:
                    conn.execute(isql)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
    finally:
        conn.execute("PRAGMA foreign_keys=ON")


def init_db(conn: sqlite3.Connection) -> None:
    _legacy_split(conn)
    for sch in (SCHEMA, SCHEMA_V9, SCHEMA_BATTLE, SCHEMA_SOCIAL, SCHEMA_USAGE, SCHEMA_OPS):
        conn.executescript(_route(sch))
    _add_column(conn, "users", "last_seen_at", "TEXT")
    _add_column(conn, "student_learning_goals", "exam_date", "TEXT")          # o'quvchi belgilagan imtihon sanasi
    _add_column(conn, "student_mistakes", "review_stage", "INTEGER NOT NULL DEFAULT 0")   # oraliq takrorlash bosqichi
    _add_column(conn, "student_mistakes", "next_review_at", "TEXT")           # keyingi takrorlash sanasi (faqat o'zlashtirilganlar)
    conn.execute("UPDATE student_mistakes SET next_review_at=date('now','+1 day') WHERE status='mastered' AND next_review_at IS NULL")
    from .services import usage as _usage
    _usage.backfill(conn)
    _add_column(conn, "students", "show_presence", "INTEGER NOT NULL DEFAULT 0")   # onlayn holat/oxirgi faollikni boshqalarga ko'rsatish; odatda YASHIRIN (eski show_online ustuni endi ishlatilmaydi)
    _add_column(conn, "students", "show_birth_date", "INTEGER NOT NULL DEFAULT 0")   # tug'ilgan kunni boshqalarga ko'rsatish (o'quvchi o'zi tanlaydi)
    # mavjud bazalar uchun migratsiyalar
    _migrate_user_roles(conn)
    for t in TRASH_TABLES:   # korzinka: o'chirilgan elementlar (status='archived' + deleted_at)
        _add_column(conn, t, "deleted_at", "TEXT")
        _add_column(conn, t, "deleted_by", "INTEGER")
        _add_column(conn, t, "prev_status", "TEXT")
    _add_column(conn, "notifications", "media_ids", "TEXT")
    _add_column(conn, "questions", "reviewer_id", "INTEGER")
    _add_column(conn, "questions", "reviewed_at", "TEXT")
    _add_column(conn, "questions", "review_required", "INTEGER NOT NULL DEFAULT 0")
    _add_column(conn, "test_attempts", "ticket_id", "INTEGER")
    _add_column(conn, "test_attempts", "mode_label", "TEXT")
    _add_column(conn, "lessons", "mini_test_id", "INTEGER")
    _add_column(conn, "lessons", "blocks", "TEXT")
    _add_column(conn, "test_collections", "lesson_id", "INTEGER")
    _add_column(conn, "questions", "source_ref", "TEXT")                       # masalan "2026:12:5" (2026 yil, 12-bilet, 5-savol)
    _add_column(conn, "questions", "needs_image", "INTEGER NOT NULL DEFAULT 0")  # savol rasmga tayanadi, lekin rasm hali yuklanmagan
    _add_column(conn, "ticket_sets", "number", "INTEGER")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS content.ux_questions_source_ref ON questions(source_ref) WHERE source_ref IS NOT NULL")
    _add_column(conn, "materials", "blocks", "TEXT")
    _add_column(conn, "users", "avatar_media_id", "INTEGER")   # media_assets kontent bazasida: bazalararo FK yo'q
    for c in ("first_name", "last_name", "phone"):      # Boshqaruvchi/Dasturchi uchun shaxsiy ma'lumot (o'quvchi/ustoz o'z jadvalida)
        _add_column(conn, "users", c, "TEXT")
    _add_column(conn, "road_signs", "i18n", "TEXT")            # {"krill": {...}, "rus": {...}} — belgi nomi/ma'nosi/guruhi tarjimalari
    from . import migrations   # T-12: raqamlangan migratsiyalar (schema_version)
    migrations.run(conn)
