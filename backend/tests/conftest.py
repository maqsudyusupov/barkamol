import pytest

from app.config import Settings
from app.db import connect, init_db
from app.errors import ServiceError
from app.seed import seed
from app.services import content, founder, structure, finance

CFG = Settings(max_failed_logins=3, session_ttl_min=60, session_idle_min=30)
PW = "Founder-pass-123"


def code_of(fn, *a, **k):
    with pytest.raises(ServiceError) as e:
        fn(*a, **k)
    return e.value.code


class World:
    """Tayyor test dunyosi: filial, kurs+narx, 2 guruh, 2 ustoz, 3 o'quvchi, savollar banki."""

    def __init__(self, conn):
        self.db = conn
        self.f = conn.execute("SELECT id FROM users WHERE role='founder'").fetchone()[0]
        self.branch = structure_branch(conn, self.f, "Markaziy filial")
        self.branch2 = structure_branch(conn, self.f, "Chilonzor filiali")
        self.course = structure.create_course(conn, self.f, "B toifa", "B", 90)["id"]
        finance.set_price(conn, self.f, self.course, 2_000_000)
        self.g1 = structure.create_group(conn, self.f, self.branch, "B-01", self.course)["id"]
        self.g2 = structure.create_group(conn, self.f, self.branch, "B-02", self.course)["id"]
        self.t1 = self.user("ustoz1", "teacher", "Bobur", "Karimov", "1990-05-10")
        self.t2 = self.user("ustoz2", "teacher", "Sardor", "Aliyev", "1988-01-02")
        structure.assign_teacher(conn, self.f, self.g1, self.t1)
        structure.assign_teacher(conn, self.f, self.g2, self.t2)
        self.s1 = self.user("ali", "student", "Ali", "Valiyev", "2005-03-21", "2026-11-01")
        self.s2 = self.user("vali", "student", "Vali", "Hasanov", "2004-07-15", "2026-11-01")
        self.s3 = self.user("sami", "student", "Sami", "Qodirov", "2003-02-11", "2026-11-01")
        self.e1 = structure.enroll_student(conn, self.f, self.s1, self.course, self.branch, self.g1)
        structure.enroll_student(conn, self.f, self.s2, self.course, self.branch, self.g1)
        structure.enroll_student(conn, self.f, self.s3, self.course, self.branch, self.g2)
        self.cat = content.create_category(conn, self.f, "Yo'l belgilari")["id"]
        self.cat2 = content.create_category(conn, self.f, "Harakat qoidalari")["id"]

    def user(self, username, role, first, last, birth, start=None):
        return founder.create_user(self.db, CFG, self.f, username=username, password="Temp-pass-1", role=role,
                                   first_name=first, last_name=last, birth_date=birth, course_start_date=start)["id"]

    def questions(self, n=30, publish=True, cat=None):
        ids = []
        for i in range(n):
            qid = content.create_question(self.db, self.f, cat or (self.cat if i % 2 == 0 else self.cat2), {
                "text": f"Savol {i}?", "options": [{"key": "a", "text": "Birinchi"}, {"key": "b", "text": "Ikkinchi"},
                                                   {"key": "c", "text": "Uchinchi"}],
                "correct": ["a"], "explanation": f"Izoh {i}"})["id"]
            if publish:
                content.set_question_status(self.db, self.f, "founder", qid, "published")
            ids.append(qid)
        return ids

    def profile(self, n=10, secs=1500, thr=8, mode="exam", publish=True, rules=None):
        pid = founder.create_exam_profile(self.db, self.f, name=f"Profil {n}", category="B", question_count=n,
                                          duration_seconds=secs, pass_threshold=thr, mode=mode,
                                          selection_rules=rules)["id"]
        if publish:
            founder.publish_exam_profile(self.db, self.f, pid)
        return pid


def structure_branch(conn, actor, name):
    return founder.create_branch(conn, actor, name)["id"]


@pytest.fixture()
def db(tmp_path):
    conn = connect(str(tmp_path / "t.db"))
    init_db(conn)
    seed(conn, "founder", PW)
    return conn


@pytest.fixture()
def w(db):
    return World(db)
