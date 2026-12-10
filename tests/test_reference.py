import re
import sqlite3
import pytest
from db.database import init_db
from services.reference import generate_reference


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_db(c)
    yield c
    c.close()


def test_format(conn):
    ref = generate_reference(2026, conn)
    assert re.match(r"^REF-\d{4}-\d{4}$", ref), f"Bad format: {ref}"


def test_first_sequence(conn):
    ref = generate_reference(2026, conn)
    assert ref == "REF-2026-0001"


def test_uniqueness(conn):
    refs = []
    for _ in range(3):
        ref = generate_reference(2026, conn)
        conn.execute(
            "INSERT INTO reports (ref_id, report_type, product_name, batch_id, "
            "date_received, reporter_type, description) VALUES (?,?,?,?,?,?,?)",
            (ref, "Product Quality Complaint", "SynthaPharma-X",
             "LOT-00042", "2026-01-01", "Healthcare Professional", "Test entry"),
        )
        conn.commit()
        refs.append(ref)
    assert refs == ["REF-2026-0001", "REF-2026-0002", "REF-2026-0003"]
    assert len(set(refs)) == 3


def test_year_rollover(conn):
    ref_2025 = generate_reference(2025, conn)
    ref_2026 = generate_reference(2026, conn)
    assert ref_2025 == "REF-2025-0001"
    assert ref_2026 == "REF-2026-0001"
