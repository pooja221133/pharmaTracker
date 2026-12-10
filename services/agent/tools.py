import re
from pydantic import BaseModel, field_validator, Field

_BATCH_RE = re.compile(r"^LOT-\d{5}$")
_REF_RE = re.compile(r"^REF-\d{4}-\d{4}$", re.IGNORECASE)
_VALID_STATUSES = {"New", "In Review", "Closed"}


def _repair_batch_id(v: str) -> str:
    """Auto-repair common batch_id typos before validation."""
    v = v.strip().upper()
    # LOT00042 → LOT-00042
    if re.match(r"^LOT\d{5}$", v):
        v = f"LOT-{v[3:]}"
    # lot-00042 already uppercased above
    return v


class SubmitIntakeReportArgs(BaseModel):
    report_type: str = Field(..., description="'Suspected Adverse Event' or 'Product Quality Complaint'")
    product_name: str = Field(..., min_length=1)
    batch_id: str = Field(..., description="Must match LOT-XXXXX after auto-repair")
    date_received: str = Field(..., description="ISO date string YYYY-MM-DD")
    reporter_type: str = Field(..., description="Healthcare Professional | Consumer | Manufacturer | Other")
    description: str = Field(..., min_length=1)
    event_description: str = ""
    event_onset_date: str = ""

    @field_validator("batch_id", mode="before")
    @classmethod
    def repair_and_validate_batch_id(cls, v: str) -> str:
        v = _repair_batch_id(v)
        if not _BATCH_RE.match(v):
            raise ValueError(
                f"batch_id '{v}' does not match ^LOT-\\d{{5}}$ "
                f"(e.g. LOT-00042). Auto-repair attempted but failed."
            )
        return v

    @field_validator("report_type")
    @classmethod
    def validate_report_type(cls, v: str) -> str:
        valid = {"Suspected Adverse Event", "Product Quality Complaint"}
        if v not in valid:
            raise ValueError(f"report_type must be one of {valid}")
        return v

    @field_validator("product_name", "description")
    @classmethod
    def no_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be blank")
        return v.strip()


class UpdateStatusArgs(BaseModel):
    ref_id: str = Field(..., description="Must match REF-YYYY-XXXX")
    new_status: str = Field(..., description="New | In Review | Closed")

    @field_validator("ref_id", mode="before")
    @classmethod
    def validate_ref_id(cls, v: str) -> str:
        v = v.strip().upper()
        if not _REF_RE.match(v):
            raise ValueError(
                f"ref_id '{v}' must match ^REF-\\d{{4}}-\\d{{4}}$ (e.g. REF-2026-0001)"
            )
        return v

    @field_validator("new_status")
    @classmethod
    def validate_new_status(cls, v: str) -> str:
        if v not in _VALID_STATUSES:
            raise ValueError(f"new_status '{v}' must be one of {_VALID_STATUSES}")
        return v
