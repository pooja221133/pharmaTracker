import re
from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, field_validator, model_validator, Field


class ReportType(str, Enum):
    ADVERSE_EVENT = "Suspected Adverse Event"
    PRODUCT_QUALITY = "Product Quality Complaint"


class ReportStatus(str, Enum):
    NEW = "New"
    IN_REVIEW = "In Review"
    CLOSED = "Closed"


class ReporterType(str, Enum):
    HEALTHCARE_PROFESSIONAL = "Healthcare Professional"
    CONSUMER = "Consumer"
    MANUFACTURER = "Manufacturer"
    OTHER = "Other"


_BATCH_RE = re.compile(r"^LOT-\d{5}$")
_REF_RE = re.compile(r"^REF-\d{4}-\d{4}$")


class BaseReport(BaseModel):
    ref_id: str = Field(..., description="Auto-generated reference ID, e.g. REF-2026-0001")
    report_type: ReportType
    product_name: str = Field(..., min_length=1)
    batch_id: str = Field(..., description="Must match LOT-XXXXX")
    date_received: date
    reporter_type: ReporterType
    description: str = Field(..., min_length=1)
    status: ReportStatus = ReportStatus.NEW

    @field_validator("batch_id")
    @classmethod
    def validate_batch_id(cls, v: str) -> str:
        if not _BATCH_RE.match(v):
            raise ValueError("batch_id must match ^LOT-\\d{5}$ (e.g. LOT-00042)")
        return v

    @field_validator("ref_id")
    @classmethod
    def validate_ref_id(cls, v: str) -> str:
        if not _REF_RE.match(v):
            raise ValueError("ref_id must match ^REF-\\d{4}-\\d{4}$ (e.g. REF-2026-0001)")
        return v

    @field_validator("product_name", "description")
    @classmethod
    def no_empty_strings(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be blank")
        return v.strip()


class AdverseEventReport(BaseReport):
    event_description: str = Field(..., min_length=1)
    event_onset_date: date

    @model_validator(mode="after")
    def report_type_must_be_ae(self) -> "AdverseEventReport":
        if self.report_type != ReportType.ADVERSE_EVENT:
            raise ValueError(
                "AdverseEventReport requires report_type 'Suspected Adverse Event'"
            )
        return self

    @field_validator("event_description")
    @classmethod
    def no_empty_event_description(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("event_description must not be blank")
        return v.strip()
