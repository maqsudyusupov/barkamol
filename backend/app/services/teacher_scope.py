"""Ustoz ruxsat doirasi: faqat o'ziga biriktirilgan guruhlar va ularning o'quvchilari (RBAC + scope)."""
from ..errors import ServiceError


def teacher_group_ids(conn, teacher_id: int) -> list[int]:
    return [r[0] for r in conn.execute(
        "SELECT group_id FROM teacher_groups WHERE teacher_id=? AND ended_at IS NULL", (teacher_id,))]


def ensure_teacher_group(conn, teacher_id: int, group_id: int) -> None:
    if not conn.execute("SELECT 1 FROM teacher_groups WHERE teacher_id=? AND group_id=? AND ended_at IS NULL",
                        (teacher_id, group_id)).fetchone():
        raise ServiceError(403, "forbidden", "Bu guruh sizga biriktirilmagan.")


def ensure_teacher_student(conn, teacher_id: int, student_id: int) -> None:
    if not conn.execute(
            "SELECT 1 FROM group_members m JOIN teacher_groups tg ON tg.group_id=m.group_id "
            "WHERE m.student_id=? AND m.left_at IS NULL AND tg.teacher_id=? AND tg.ended_at IS NULL",
            (student_id, teacher_id)).fetchone():
        raise ServiceError(403, "forbidden", "Bu o'quvchi sizning guruhingizda emas.")
