import sqlite3
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent.parent / "data" / "pharma_tracker.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS reports (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ref_id      TEXT    NOT NULL UNIQUE,
            report_type TEXT    NOT NULL,
            product_name TEXT   NOT NULL,
            batch_id    TEXT    NOT NULL,
            date_received TEXT  NOT NULL,
            reporter_type TEXT  NOT NULL,
            description TEXT    NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'New',
            event_description  TEXT,
            event_onset_date   TEXT,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp    TEXT    NOT NULL DEFAULT (datetime('now')),
            action       TEXT    NOT NULL,
            ref_id       TEXT    NOT NULL,
            field_changed TEXT,
            old_value    TEXT,
            new_value    TEXT
        );
    """)
    conn.commit()


def insert_report(conn: sqlite3.Connection, report) -> None:
    data = report.model_dump(mode="json")
    conn.execute(
        """
        INSERT INTO reports
            (ref_id, report_type, product_name, batch_id, date_received,
             reporter_type, description, status, event_description, event_onset_date)
        VALUES
            (:ref_id, :report_type, :product_name, :batch_id, :date_received,
             :reporter_type, :description, :status, :event_description, :event_onset_date)
        """,
        {
            "ref_id": data["ref_id"],
            "report_type": data["report_type"],
            "product_name": data["product_name"],
            "batch_id": data["batch_id"],
            "date_received": data["date_received"],
            "reporter_type": data["reporter_type"],
            "description": data["description"],
            "status": data["status"],
            "event_description": data.get("event_description"),
            "event_onset_date": data.get("event_onset_date"),
        },
    )
    conn.commit()


def get_report_by_ref(conn: sqlite3.Connection, ref_id: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM reports WHERE ref_id = ?", (ref_id,)
    ).fetchone()


def list_reports(
    conn: sqlite3.Connection,
    status_filter: Optional[str] = None,
    type_filter: Optional[str] = None,
) -> list[sqlite3.Row]:
    query = "SELECT * FROM reports WHERE 1=1"
    params: list = []
    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)
    if type_filter:
        query += " AND report_type = ?"
        params.append(type_filter)
    query += " ORDER BY created_at DESC"
    return conn.execute(query, params).fetchall()


def update_status(
    conn: sqlite3.Connection,
    ref_id: str,
    new_status: str,
) -> None:
    conn.execute(
        "UPDATE reports SET status = ? WHERE ref_id = ?",
        (new_status, ref_id),
    )
    conn.commit()
