import pytest
from datetime import date
from pydantic import ValidationError

from models.schemas import (
    BaseReport,
    AdverseEventReport,
    ReportType,
    ReportStatus,
    ReporterType,
)

VALID_BASE = dict(
    ref_id="REF-2026-0001",
    report_type=ReportType.PRODUCT_QUALITY,
    product_name="SynthaPharma-X",
    batch_id="LOT-00042",
    date_received=date(2026, 1, 15),
    reporter_type=ReporterType.HEALTHCARE_PROFESSIONAL,
    description="Tablet discolouration observed in blister pack.",
)

VALID_AE = dict(
    ref_id="REF-2026-0002",
    report_type=ReportType.ADVERSE_EVENT,
    product_name="NovaCure-Z",
    batch_id="LOT-00099",
    date_received=date(2026, 3, 10),
    reporter_type=ReporterType.CONSUMER,
    description="Patient reported symptoms after administration.",
    event_description="Localised rash appearing 2 hours post-dose.",
    event_onset_date=date(2026, 3, 10),
)


# ── BaseReport valid ──────────────────────────────────────────────────────────

def test_base_report_valid():
    r = BaseReport(**VALID_BASE)
    assert r.ref_id == "REF-2026-0001"
    assert r.status == ReportStatus.NEW
    assert r.batch_id == "LOT-00042"


def test_default_status_is_new():
    r = BaseReport(**VALID_BASE)
    assert r.status == ReportStatus.NEW


# ── batch_id validation ───────────────────────────────────────────────────────

def test_batch_id_valid_formats():
    for b in ["LOT-00001", "LOT-99999", "LOT-00042"]:
        r = BaseReport(**{**VALID_BASE, "batch_id": b})
        assert r.batch_id == b


@pytest.mark.parametrize("bad_batch", [
    "lot-00042",    # lowercase
    "LOT-0042",     # 4 digits
    "LOT-000420",   # 6 digits
    "LOT00042",     # missing hyphen
    "BATCH-00042",  # wrong prefix
    "",             # empty
])
def test_batch_id_invalid(bad_batch):
    with pytest.raises(ValidationError) as exc_info:
        BaseReport(**{**VALID_BASE, "batch_id": bad_batch})
    assert "batch_id" in str(exc_info.value)


# ── ref_id validation ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("bad_ref", [
    "ref-2026-0001",   # lowercase
    "REF-26-0001",     # 2-digit year
    "REF-2026-001",    # 3-digit seq
    "REF20260001",     # missing hyphens
])
def test_ref_id_invalid(bad_ref):
    with pytest.raises(ValidationError):
        BaseReport(**{**VALID_BASE, "ref_id": bad_ref})


# ── Missing mandatory fields ──────────────────────────────────────────────────

@pytest.mark.parametrize("field", ["product_name", "batch_id", "description"])
def test_missing_field_raises(field):
    data = {**VALID_BASE}
    data[field] = ""
    with pytest.raises(ValidationError):
        BaseReport(**data)


# ── AdverseEventReport valid ──────────────────────────────────────────────────

def test_adverse_event_valid():
    r = AdverseEventReport(**VALID_AE)
    assert r.event_description == "Localised rash appearing 2 hours post-dose."
    assert r.report_type == ReportType.ADVERSE_EVENT


def test_ae_wrong_report_type_raises():
    bad = {**VALID_AE, "report_type": ReportType.PRODUCT_QUALITY}
    with pytest.raises(ValidationError) as exc_info:
        AdverseEventReport(**bad)
    assert "report_type" in str(exc_info.value).lower() or "AdverseEventReport" in str(exc_info.value)


def test_ae_missing_event_description_raises():
    with pytest.raises(ValidationError):
        AdverseEventReport(**{**VALID_AE, "event_description": ""})


def test_ae_missing_event_onset_date_raises():
    data = {k: v for k, v in VALID_AE.items() if k != "event_onset_date"}
    with pytest.raises(ValidationError):
        AdverseEventReport(**data)


# ── Serialisation round-trip ──────────────────────────────────────────────────

def test_base_report_serialises():
    r = BaseReport(**VALID_BASE)
    d = r.model_dump(mode="json")
    assert d["batch_id"] == "LOT-00042"
    assert d["status"] == "New"


def test_ae_report_serialises():
    r = AdverseEventReport(**VALID_AE)
    d = r.model_dump(mode="json")
    assert d["event_onset_date"] == "2026-03-10"
