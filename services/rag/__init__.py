from dataclasses import dataclass, field


@dataclass
class Document:
    doc_id: str
    text: str
    source: str = ""


# Fictional SOP seed corpus — always present regardless of DB state
SOP_DOCUMENTS: list[Document] = [
    Document(
        doc_id="SOP-AE-001",
        text=(
            "Standard Operating Procedure for Adverse Event Intake: "
            "All suspected adverse events including anaphylaxis, dyspnea, difficulty breathing, "
            "localised rash, oedema, urticaria, and syncope must be recorded within 24 hours of receipt. "
            "Reporter type must be identified as Healthcare Professional, Consumer, or Manufacturer. "
            "No real patient identifiers may be recorded. Use synthetic reference codes only."
        ),
        source="sop",
    ),
    Document(
        doc_id="SOP-PQ-001",
        text=(
            "Standard Operating Procedure for Product Quality Complaints: "
            "Product quality complaints include tablet discolouration, particulate matter, "
            "packaging defects, batch contamination, seal integrity failures, and labelling errors. "
            "Batch number format must conform to LOT-XXXXX pattern with five numeric digits. "
            "Retain sample for investigation if reported within retention period."
        ),
        source="sop",
    ),
    Document(
        doc_id="SOP-WF-001",
        text=(
            "Workflow Lifecycle SOP: Reports progress through three sequential states: "
            "New, In Review, and Closed. Transitions must be sequential — skipping states is prohibited. "
            "Closing a report requires Human-in-the-Loop (HITL) compliance approval. "
            "All status changes are recorded in the immutable audit log with timestamp. "
            "No audit record may be updated or deleted after creation."
        ),
        source="sop",
    ),
    Document(
        doc_id="SOP-AUD-001",
        text=(
            "Audit and Traceability SOP: Every report creation, status transition, and HITL approval "
            "must generate an audit log entry containing timestamp, action type, and reference ID. "
            "Sensitive field values such as free-text descriptions are excluded from audit payloads. "
            "Audit records are INSERT-only and serve as the system's immutable event ledger."
        ),
        source="sop",
    ),
]
