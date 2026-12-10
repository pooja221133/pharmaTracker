import sqlite3


def generate_reference(year: int, conn: sqlite3.Connection) -> str:
    """Return next REF-YYYY-XXXX for the given year, zero-padded to 4 digits.

    COUNT-then-INSERT is non-atomic; concurrent submissions may produce the same
    sequence number. The UNIQUE constraint on ref_id will surface the conflict —
    callers should retry on IntegrityError if concurrency is needed.
    """
    row = conn.execute(
        "SELECT COUNT(*) FROM reports WHERE ref_id LIKE ?",
        (f"REF-{year}-%",),
    ).fetchone()
    next_seq = (row[0] if row else 0) + 1
    return f"REF-{year}-{next_seq:04d}"
