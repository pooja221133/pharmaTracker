import sqlite3
import pytest
from datetime import date

from db.database import init_db, insert_report, get_report_by_ref, update_status
from services.audit import log_event, get_audit_trail
from services.workflow import transition_status, next_status, WorkflowError
from models.schemas import BaseReport, ReportType, ReporterType


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_db(c)
    yield c
    c.close()


@pytest.fixture
def saved_report(conn):
    report = BaseReport(
        ref_id="REF-2026-0001",
        report_type=ReportType.PRODUCT_QUALITY,
        product_name="SynthaPharma-X",
        batch_id="LOT-00042",
        date_received=date(2026, 1, 15),
        reporter_type=ReporterType.HEALTHCARE_PROFESSIONAL,
        description="Tablet discolouration observed.",
    )
    insert_report(conn, report)
    log_event(conn, action="CREATED", ref_id=report.ref_id)
    return report


# ── next_status helper ────────────────────────────────────────────────────────

def test_next_status_new():
    assert next_status("New") == "In Review"

def test_next_status_in_review():
    assert next_status("In Review") == "Closed"

def test_next_status_closed_is_terminal():
    assert next_status("Closed") is None


# ── Legal transitions ─────────────────────────────────────────────────────────

def test_new_to_in_review_allowed():
    result = transition_status("New", "In Review")
    assert result == "In Review"

def test_in_review_to_closed_with_hitl():
    result = transition_status("In Review", "Closed", hitl_approved=True)
    assert result == "Closed"


# ── Illegal transitions ───────────────────────────────────────────────────────

def test_new_to_closed_raises():
    with pytest.raises(WorkflowError, match="Illegal transition"):
        transition_status("New", "Closed")

def test_in_review_to_new_raises():
    with pytest.raises(WorkflowError, match="Illegal transition"):
        transition_status("In Review", "New")

def test_closed_is_terminal_raises():
    with pytest.raises(WorkflowError, match="terminal"):
        transition_status("Closed", "New")

def test_closed_to_in_review_raises():
    with pytest.raises(WorkflowError, match="terminal"):
        transition_status("Closed", "In Review")

def test_unknown_status_raises():
    with pytest.raises(WorkflowError, match="Unknown"):
        transition_status("Pending", "New")


# ── HITL gate ─────────────────────────────────────────────────────────────────

def test_in_review_to_closed_without_hitl_raises():
    with pytest.raises(WorkflowError, match="HITL"):
        transition_status("In Review", "Closed", hitl_approved=False)

def test_in_review_to_closed_hitl_false_explicit():
    with pytest.raises(WorkflowError):
        transition_status("In Review", "Closed")  # default hitl_approved=False


# ── DB integration: audit row on each transition ──────────────────────────────

def test_status_change_audit_row(conn, saved_report):
    transition_status("New", "In Review")
    update_status(conn, saved_report.ref_id, "In Review")
    log_event(
        conn, action="STATUS_CHANGE", ref_id=saved_report.ref_id,
        field_changed="status", old_value="New", new_value="In Review",
    )
    trail = get_audit_trail(conn, saved_report.ref_id)
    actions = [r["action"] for r in trail]
    assert "STATUS_CHANGE" in actions

def test_hitl_approval_audit_row(conn, saved_report):
    update_status(conn, saved_report.ref_id, "In Review")
    log_event(conn, action="STATUS_CHANGE", ref_id=saved_report.ref_id,
              field_changed="status", old_value="New", new_value="In Review")
    transition_status("In Review", "Closed", hitl_approved=True)
    update_status(conn, saved_report.ref_id, "Closed")
    log_event(conn, action="HITL_APPROVED", ref_id=saved_report.ref_id)
    log_event(conn, action="STATUS_CHANGE", ref_id=saved_report.ref_id,
              field_changed="status", old_value="In Review", new_value="Closed")
    trail = get_audit_trail(conn, saved_report.ref_id)
    actions = [r["action"] for r in trail]
    assert "HITL_APPROVED" in actions
    assert "STATUS_CHANGE" in actions

def test_full_lifecycle_db(conn, saved_report):
    ref = saved_report.ref_id

    # New → In Review
    transition_status("New", "In Review")
    update_status(conn, ref, "In Review")
    row = get_report_by_ref(conn, ref)
    assert row["status"] == "In Review"

    # In Review → Closed (with HITL)
    transition_status("In Review", "Closed", hitl_approved=True)
    update_status(conn, ref, "Closed")
    row = get_report_by_ref(conn, ref)
    assert row["status"] == "Closed"

def test_closed_report_no_further_db_transition(conn, saved_report):
    update_status(conn, saved_report.ref_id, "Closed")
    with pytest.raises(WorkflowError, match="terminal"):
        transition_status("Closed", "New")
