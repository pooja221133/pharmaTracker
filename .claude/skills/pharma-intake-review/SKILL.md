# Pharma Intake Review Skill

Review checklist for the Pharma Safety Intake & Triage Tracker codebase.
Run this skill after each milestone to verify compliance with CLAUDE.md rules.

---

## 1. Data Minimization (No PII Leakage)

- [ ] No real patient names, identifiers, or medical history in any file, test, or fixture
- [ ] `audit_log` table stores no description or event_description values (must be `[REDACTED]`)
- [ ] `_SENSITIVE_FIELDS` in `services/audit.py` covers: `description`, `event_description`, `product_name`, `reporter_type`
- [ ] All test fixtures use fictional data (e.g., `SynthaPharma-X`, `LOT-00042`, `NovaCure-Z`)
- [ ] No PII fields defined in any Pydantic schema

## 2. Error Handling Completeness

- [ ] Every form field shows a context-specific error message when blank or invalid
- [ ] `batch_id` validation error message names the required format (`^LOT-\d{5}$`)
- [ ] `ValidationError` from Pydantic is caught and surfaced per-field in the UI
- [ ] Unexpected DB exceptions are caught and shown as user-friendly errors (not stack traces)
- [ ] Workflow illegal transition raises a clear error (not a silent no-op)

## 3. Auditability (Every State Change Logged)

- [ ] Report creation → `log_event(action="CREATED", ref_id=...)`
- [ ] Every status transition → `log_event(action="STATUS_CHANGE", field_changed="status", old_value=..., new_value=...)`
- [ ] HITL approval for Close → recorded in audit log with `action="HITL_APPROVED"`
- [ ] `audit_log` table is INSERT-only: no UPDATE or DELETE issued by application code
- [ ] `get_audit_trail()` returns rows in ascending timestamp order

## 4. Test Coverage Per Module

- [ ] `tests/test_reference.py` — format, uniqueness, year-rollover
- [ ] `tests/test_schemas.py` — valid models, batch_id regex (valid + 6 invalid variants), missing fields, AE extension, serialisation
- [ ] `tests/test_audit.py` — INSERT-only convention, sensitive field redaction, non-sensitive pass-through, DB round-trip
- [ ] `tests/test_workflow.py` — legal transitions, illegal transitions blocked, HITL gate, audit row on each transition
- [ ] `tests/test_rag.py` — BM25 keyword match, dense synonym match, RRF merging, cross-encoder threshold
- [ ] `tests/test_circuit_breaker.py` — trips at 2 consecutive identical invalid calls, resets on valid call
- [ ] All tests use in-memory SQLite (`:memory:`) — no file DB created during test runs

## 5. Scope Boundary Compliance

- [ ] No causality assessment, treatment recommendation, or reportability determination anywhere in code or UI copy
- [ ] Safe-harbor disclaimer present in every Streamlit page footer
- [ ] No external API calls, no cloud dependencies, no internet access
- [ ] All data persisted to local SQLite only
