import json
import sqlite3

from ..db import utcnow


def log(conn: sqlite3.Connection, actor_id, action: str, entity_type: str,
        entity_id=None, before=None, after=None) -> None:
    """Audit yozuvi. Chaqiruvchining tranzaksiyasi ichida ishlatiladi (atomiklik uchun)."""
    conn.execute(
        "INSERT INTO audit_logs(actor_id, action, entity_type, entity_id, before_data, after_data, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (
            actor_id, action, entity_type,
            None if entity_id is None else str(entity_id),
            None if before is None else json.dumps(before, ensure_ascii=False),
            None if after is None else json.dumps(after, ensure_ascii=False),
            utcnow(),
        ),
    )
