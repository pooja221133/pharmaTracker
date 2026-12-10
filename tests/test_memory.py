import sqlite3
import pytest
from db.database import init_db, insert_report
from services.agent.memory import ShortTermMemory, LongTermMemory
from services.audit import log_event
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


# ── ShortTermMemory ───────────────────────────────────────────────────────────

def test_stm_empty_on_init():
    stm = ShortTermMemory()
    assert stm.get_trace() == []


def test_stm_add_step():
    stm = ShortTermMemory()
    stm.add_step("thought1", "action1", "observation1")
    trace = stm.get_trace()
    assert len(trace) == 1
    assert trace[0].thought == "thought1"
    assert trace[0].action == "action1"
    assert trace[0].observation == "observation1"


def test_stm_multiple_steps_ordered():
    stm = ShortTermMemory()
    stm.add_step("t1", "a1", "o1")
    stm.add_step("t2", "a2", "o2")
    trace = stm.get_trace()
    assert len(trace) == 2
    assert trace[0].thought == "t1"
    assert trace[1].thought == "t2"


def test_stm_clear_empties_trace():
    stm = ShortTermMemory()
    stm.add_step("t", "a", "o")
    stm.clear()
    assert stm.get_trace() == []


def test_stm_get_trace_returns_copy():
    stm = ShortTermMemory()
    stm.add_step("t", "a", "o")
    trace = stm.get_trace()
    trace.clear()
    assert len(stm.get_trace()) == 1


# ── LongTermMemory ────────────────────────────────────────────────────────────

def test_ltm_get_report_found(conn):
    report = BaseReport(**VALID_REPORT)
    insert_report(conn, report)
    ltm = LongTermMemory(conn)
    row = ltm.get_report("REF-2026-0001")
    assert row is not None
    assert row["ref_id"] == "REF-2026-0001"


def test_ltm_get_report_not_found(conn):
    ltm = LongTermMemory(conn)
    row = ltm.get_report("REF-9999-9999")
    assert row is None


def test_ltm_list_reports(conn):
    report = BaseReport(**VALID_REPORT)
    insert_report(conn, report)
    ltm = LongTermMemory(conn)
    rows = ltm.list_reports()
    assert len(rows) == 1


def test_ltm_list_reports_status_filter(conn):
    report = BaseReport(**VALID_REPORT)
    insert_report(conn, report)
    ltm = LongTermMemory(conn)
    new_rows = ltm.list_reports(status_filter="New")
    closed_rows = ltm.list_reports(status_filter="Closed")
    assert len(new_rows) == 1
    assert len(closed_rows) == 0


def test_ltm_get_audit_trail(conn):
    log_event(conn, action="CREATED", ref_id="REF-2026-0001")
    ltm = LongTermMemory(conn)
    trail = ltm.get_audit_trail("REF-2026-0001")
    assert len(trail) == 1
    assert trail[0]["action"] == "CREATED"
