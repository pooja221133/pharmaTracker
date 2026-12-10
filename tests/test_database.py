import sqlite3
import pytest
from db.database import init_db, insert_report, get_report_by_ref, list_reports, update_status
from models.schemas import BaseReport, ReportType, ReporterType
from datetime import date

VALID_REPORT = dict(
    ref_id="REF-2026-0001",
    report_type=ReportType.PRODUCT_QUALITY,
    product_name="SynthaPharma-X",
    batch_id="LOT-00042",
    date_received=date(2026, 1, 15),
    reporter_type=ReporterType.HEALTHCARE_PROFESSIONAL,
    description="Tablet discolouration observed.",
)


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_db(c)
    yield c
    c.close()


def test_init_db_idempotent(conn):
    init_db(conn)
    init_db(conn)
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    names = {t["name"] for t in tables}
    assert "reports" in names
    assert "audit_log" in names


def test_get_report_by_ref_not_found(conn):
    assert get_report_by_ref(conn, "REF-9999-9999") is None


def test_list_reports_empty(conn):
    assert list_reports(conn) == []


def test_list_reports_returns_all(conn):
    insert_report(conn, BaseReport(**VALID_REPORT))
    assert len(list_reports(conn)) == 1


def test_list_reports_status_filter(conn):
    insert_report(conn, BaseReport(**VALID_REPORT))
    assert len(list_reports(conn, status_filter="New")) == 1
    assert len(list_reports(conn, status_filter="Closed")) == 0


def test_list_reports_type_filter(conn):
    insert_report(conn, BaseReport(**VALID_REPORT))
    assert len(list_reports(conn, type_filter="Product Quality Complaint")) == 1
    assert len(list_reports(conn, type_filter="Suspected Adverse Event")) == 0


def test_update_status(conn):
    insert_report(conn, BaseReport(**VALID_REPORT))
    update_status(conn, "REF-2026-0001", "In Review")
    row = get_report_by_ref(conn, "REF-2026-0001")
    assert row["status"] == "In Review"
