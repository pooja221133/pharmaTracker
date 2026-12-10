import pytest
from services.agent.circuit_breaker import CircuitBreaker
from services.agent.router import route, RouteType
from services.agent.tools import SubmitIntakeReportArgs, UpdateStatusArgs
from pydantic import ValidationError


# ══════════════════════════════════════════════════════════════════════════════
# Circuit Breaker
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def cb():
    return CircuitBreaker()


def test_single_failure_does_not_trip(cb):
    tripped = cb.record_failure("update_status", "REF-2026-0001:INVALID")
    assert not tripped
    assert not cb.is_tripped
    assert cb.consecutive_failures == 1


def test_trips_on_second_identical_failure(cb):
    cb.record_failure("update_status", "REF-2026-0001:INVALID")
    tripped = cb.record_failure("update_status", "REF-2026-0001:INVALID")
    assert tripped
    assert cb.is_tripped


def test_different_signatures_do_not_trip(cb):
    cb.record_failure("update_status", "REF-2026-0001:INVALID")
    tripped = cb.record_failure("update_status", "REF-2026-0002:INVALID")
    assert not tripped
    assert not cb.is_tripped


def test_different_tool_does_not_continue_count(cb):
    cb.record_failure("update_status", "REF-2026-0001:INVALID")
    cb.record_failure("submit_intake_report", "REF-2026-0001:INVALID")
    assert not cb.is_tripped


def test_success_resets_counter(cb):
    cb.record_failure("update_status", "REF-2026-0001:INVALID")
    cb.record_success()
    assert cb.consecutive_failures == 0
    assert not cb.is_tripped


def test_success_after_trip_resets(cb):
    cb.record_failure("update_status", "X:Y")
    cb.record_failure("update_status", "X:Y")
    assert cb.is_tripped
    cb.record_success()
    assert not cb.is_tripped


def test_stays_tripped_on_further_failures(cb):
    cb.record_failure("update_status", "X:Y")
    cb.record_failure("update_status", "X:Y")
    result = cb.record_failure("update_status", "X:Y")
    assert result is True
    assert cb.is_tripped


def test_manual_reset(cb):
    cb.record_failure("tool", "args")
    cb.record_failure("tool", "args")
    assert cb.is_tripped
    cb.reset()
    assert not cb.is_tripped
    assert cb.consecutive_failures == 0


def test_interleaved_different_then_same(cb):
    cb.record_failure("tool", "A")
    cb.record_failure("tool", "B")   # resets counter
    tripped = cb.record_failure("tool", "A")  # counter=1 again (sig changed to A)
    assert not tripped


def test_max_failures_constant_is_two():
    assert CircuitBreaker.MAX_FAILURES == 2


# ══════════════════════════════════════════════════════════════════════════════
# Router
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("query,expected", [
    ("hello", RouteType.DIRECT),
    ("hi", RouteType.DIRECT),
    ("help", RouteType.DIRECT),
    ("thanks", RouteType.DIRECT),
    ("submit new report", RouteType.INTAKE),
    ("new report for adverse event", RouteType.INTAKE),
    ("create report", RouteType.INTAKE),
    ("update status of REF-2026-0001 to In Review", RouteType.STATUS),
    ("transition REF-2026-0001 to closed", RouteType.STATUS),
    ("close report REF-2026-0001", RouteType.STATUS),
    ("REF-2026-0001 in review", RouteType.STATUS),
    ("what is the sop for adverse events", RouteType.RAG),
    ("how to handle tablet discolouration", RouteType.RAG),
    ("LOT-00042 batch recall procedure", RouteType.RAG),
])
def test_router(query, expected):
    assert route(query) == expected


def test_router_greeting_exceeds_token_limit():
    # 6 tokens: greeting keyword present but len > _MAX_GREETING_TOKENS=4 → not DIRECT
    assert route("hello can you help me today") != RouteType.DIRECT


def test_router_empty_string():
    assert route("") == RouteType.RAG


def test_router_intake_takes_priority_over_status():
    # Both "new report" (INTAKE phrase) and REF + status value present — INTAKE wins
    assert route("new report for REF-2026-0001 in review") == RouteType.INTAKE


# ══════════════════════════════════════════════════════════════════════════════
# Tool Schemas
# ══════════════════════════════════════════════════════════════════════════════

def test_submit_valid():
    args = SubmitIntakeReportArgs(
        report_type="Product Quality Complaint",
        product_name="SynthaPharma-X",
        batch_id="LOT-00042",
        date_received="2026-01-15",
        reporter_type="Healthcare Professional",
        description="Tablet discolouration observed.",
    )
    assert args.batch_id == "LOT-00042"


def test_submit_batch_id_auto_repair_uppercase():
    args = SubmitIntakeReportArgs(
        report_type="Product Quality Complaint",
        product_name="SynthaPharma-X",
        batch_id="lot-00042",
        date_received="2026-01-15",
        reporter_type="Consumer",
        description="Test.",
    )
    assert args.batch_id == "LOT-00042"


def test_submit_batch_id_auto_repair_missing_hyphen():
    args = SubmitIntakeReportArgs(
        report_type="Product Quality Complaint",
        product_name="SynthaPharma-X",
        batch_id="LOT00042",
        date_received="2026-01-15",
        reporter_type="Consumer",
        description="Test.",
    )
    assert args.batch_id == "LOT-00042"


def test_submit_invalid_batch_id_raises():
    with pytest.raises(ValidationError) as exc:
        SubmitIntakeReportArgs(
            report_type="Product Quality Complaint",
            product_name="SynthaPharma-X",
            batch_id="BATCH-00042",
            date_received="2026-01-15",
            reporter_type="Consumer",
            description="Test.",
        )
    assert "batch_id" in str(exc.value)


def test_update_status_valid():
    args = UpdateStatusArgs(ref_id="REF-2026-0001", new_status="In Review")
    assert args.ref_id == "REF-2026-0001"
    assert args.new_status == "In Review"


def test_update_status_ref_id_auto_uppercase():
    args = UpdateStatusArgs(ref_id="ref-2026-0001", new_status="Closed")
    assert args.ref_id == "REF-2026-0001"


def test_update_status_invalid_ref_raises():
    with pytest.raises(ValidationError):
        UpdateStatusArgs(ref_id="MISSING", new_status="Closed")


def test_update_status_invalid_status_raises():
    with pytest.raises(ValidationError):
        UpdateStatusArgs(ref_id="REF-2026-0001", new_status="Pending")
