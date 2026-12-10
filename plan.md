# Pharma Safety Intake & Triage Tracker — Implementation Plan

## Context

A pharmaceutical enterprise needs a local-only Streamlit web application to replace manual spreadsheet intake of product quality complaints and suspected adverse event reports. The system must enforce mandatory field validation, track multi-stage review workflows, maintain immutable audit logs, and provide a hybrid RAG pipeline for historical SOP lookups — all using strictly fictional/synthetic data with zero PII.

This plan breaks the build into 6 sequential milestones (A–F). Each milestone ends with a full `pytest` run and a UI review before proceeding.

---

## Milestone A — Skeleton Setup

**Goal:** Establish the runnable project foundation. No business logic yet.

**Files to create:**
- `requirements.txt` — all dependencies pinned
- `app.py` — Streamlit stub (title + safe-harbor footer only)
- `db/__init__.py`, `db/database.py` — SQLite connection helper, `init_db()` creating tables (reports, audit_log)
- `models/__init__.py`
- `services/__init__.py`
- `services/reference.py` — `generate_reference(year, db_conn) -> str` producing `REF-YYYY-XXXX`
- `tests/__init__.py`
- `tests/test_reference.py` — asserts format, uniqueness, year-rollover

**Key rules applied:** SQLite only, REF-YYYY-XXXX format, no PII anywhere.

**Verification:** `pytest tests/test_reference.py` passes; `streamlit run app.py` shows title and footer.

---

## Milestone B — Intake Form & Schemas

**Goal:** Pydantic models + Streamlit intake form wired together. No DB writes yet.

**Files to create/extend:**
- `models/schemas.py` — two Pydantic v2 models:
  - `BaseReport`: ref_id, report_type (Adverse Event | Product Quality Complaint), product_name, batch_id (`^LOT-\d{5}$`), date_received, reporter_type, description, status (default `New`)
  - `AdverseEventReport(BaseReport)`: event_description, event_onset_date (no patient identifiers)
- `app.py` — intake form page with all mandatory fields, report-type selector, conditional AE fields
- `tests/test_schemas.py` — validates required fields, batch_id regex, AE extension, invalid inputs raise `ValidationError`

**Key rules applied:** Pydantic strict validation, `^LOT-\d{5}$` regex, no PII fields, fictional data in tests.

**Verification:** `pytest tests/test_schemas.py` passes; form renders in Streamlit with correct field visibility.

---

## Milestone C — Validation & Persistence

**Goal:** Form submission writes to SQLite, audit log records every creation, error messages display in UI.

**Files to create/extend:**
- `db/database.py` — `insert_report()`, `get_report_by_ref()`, `list_reports()`; audit table is INSERT-only
- `services/audit.py` — `log_event(action, ref_id, field_changed, old_val, new_val)` — excludes description/PII fields
- `app.py` — on submit: validate → insert → audit log entry → show success with REF id; on error: show context-sensitive field-level error messages
- `tests/test_audit.py` — asserts INSERT-only constraint (no UPDATE/DELETE), payload excludes sensitive fields
- `tests/test_schemas.py` — extended with DB round-trip tests

**Key rules applied:** Immutable audit rows, no PII in audit log, explicit error messages per missing field.

**Verification:** `pytest tests/test_audit.py tests/test_schemas.py` passes; form submission creates DB record and audit entry visible in SQLite; missing-field errors display per field.

---

## Milestone D — Dashboard & Workflow Lifecycle

**Goal:** Tabular dashboard with filters, status transitions enforced, HITL gate on Close.

**Files to create/extend:**
- `services/workflow.py` — `transition_status(current, requested) -> str | ValidationError`; legal path only: `New → In Review → Closed`; `In Review → Closed` requires `hitl_approved=True`
- `app.py` — Dashboard page: table of all reports, filter by status and report_type, per-row status transition button, HITL approval checkbox gating Close action
- `db/database.py` — `update_status(ref_id, new_status, hitl_approved)` writes audit row on each change
- `tests/test_workflow.py` — asserts illegal transitions raise errors, HITL gate blocks Close without approval, audit row created per transition

**Key rules applied:** New→In Review→Closed only, HITL gate mandatory, audit on every state change.

**Verification:** `pytest tests/test_workflow.py` passes; dashboard shows reports with working filters and transition buttons; illegal transitions blocked in UI.

---

## Milestone E — Hybrid RAG Pipeline

**Goal:** 4-stage retrieval pipeline answering historical SOP/report queries.

**Files to create:**
- `services/rag/bm25_retriever.py` — BM25 index over report corpus; k1=1.4, b=0.75; returns top-50 candidates
- `services/rag/dense_retriever.py` — Sentence-Transformers bi-encoder; 512-token chunks, 64-token overlap; cosine similarity; returns top-50 candidates
- `services/rag/rrf.py` — Reciprocal Rank Fusion; k=60; merges BM25 and dense top-50 lists
- `services/rag/reranker.py` — Cross-Encoder over fused pool; filters score < 0.40; returns top 3–5 chunks
- `app.py` — RAG query page: text input, calls pipeline, displays retrieved chunks with scores
- `tests/test_rag.py` — unit tests for each stage: BM25 keyword match, dense synonym match, RRF merging, cross-encoder threshold filtering

**Key rules applied:** BM25 k1=1.2–1.5/b=0.75, 512-token/64-overlap chunks, RRF k=60 top-50 fusion, cross-encoder ≥0.40 threshold, top 3–5 to LLM.

**Verification:** `pytest tests/test_rag.py` passes; RAG page returns relevant chunks for fictional test queries.

---

## Milestone F — Agentic Workflow Orchestration

**Goal:** 5-step control plane governing intake, validation, and RAG via deterministic agent.

**Files to create:**
- `services/agent/tools.py` — Pydantic-validated tool definitions: `submit_intake_report`, `update_status`; strict regex matching on batch_id; auto-repair typos or return structured `ValidationError`
- `services/agent/memory.py` — Short-term: volatile ReAct (Thought-Action-Observation) trace list; Long-term: SQLite persistence of report state, status logs, audit history
- `services/agent/router.py` — Semantic intent router: (1) Direct Response for greetings, (2) Hybrid RAG for SOP lookups, (3) Intake Form Tool for new submissions, (4) Status Workflow Manager for triage updates
- `services/agent/circuit_breaker.py` — Tracks consecutive identical invalid tool calls; halts execution after 2 consecutive failures on same call signature
- `app.py` — Agent chat interface page wired to router
- `tests/test_circuit_breaker.py` — asserts breaker trips at exactly 2 consecutive identical invalid calls, resets on valid call

**Key rules applied:** Pydantic tool validation, ReAct short-term + SQLite long-term memory, 4-route semantic router, HITL gate on Close, circuit breaker at 2 retries.

**Verification:** `pytest tests/test_circuit_breaker.py` passes; agent chat routes correctly for each intent type; circuit breaker halts on repeated invalid tool args.

---

## Governance & Review Deliverables (alongside code milestones)

| Artifact | When | Detail |
|---|---|---|
| `.claude/settings.json` | Milestone A | PostToolUse hook logging file-edit events to `.claude/audit_hook.log` (timestamp, tool, path only — no content) |
| `.claude/skills/pharma-intake-review/SKILL.md` | Milestone C | Checklists: data minimization, error handling, auditability, test coverage |

---

## Cross-Cutting Constraints (all milestones)

- Safe-harbor disclaimer in every Streamlit page footer
- Zero PII in any file, table column, test fixture, or audit log
- Fictional product names and batch numbers in all tests (e.g., `LOT-00042`, `SynthaPharma-X`)
- No cloud calls, no external APIs, no internet access
- `pytest` must pass with zero failures before milestone sign-off
