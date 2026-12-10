import sqlite3
from typing import Optional

# Fields whose values must never appear in audit log rows
_SENSITIVE_FIELDS = frozenset({
    "description",
    "event_description",
    "product_name",
    "reporter_type",
})


def log_event(
    conn: sqlite3.Connection,
    action: str,
    ref_id: str,
    field_changed: Optional[str] = None,
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
) -> None:
    """INSERT-only audit entry. Values are redacted for sensitive fields."""
    if field_changed in _SENSITIVE_FIELDS:
        old_value = "[REDACTED]"
        new_value = "[REDACTED]"

    conn.execute(
        """
        INSERT INTO audit_log (action, ref_id, field_changed, old_value, new_value)
        VALUES (?, ?, ?, ?, ?)
        """,
        (action, ref_id, field_changed, old_value, new_value),
    )
    conn.commit()


def get_audit_trail(conn: sqlite3.Connection, ref_id: str) -> list:
    return conn.execute(
        "SELECT * FROM audit_log WHERE ref_id = ? ORDER BY timestamp ASC",
        (ref_id,),
    ).fetchall()
