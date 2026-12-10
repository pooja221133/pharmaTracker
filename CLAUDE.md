# Pharma Safety Intake & Triage Tracker — CLAUDE.md

## Project Overview

A lightweight, local-only Streamlit web application for capturing pharmaceutical product quality complaints
and suspected adverse event reports. Provides intake validation, multi-stage review workflow, immutable
audit logging, and a hybrid RAG pipeline for historical SOP lookups.

---

## Strict Non-Clinical Scope Boundary

The system MUST NEVER:
- Assess causality between products and events
- Recommend or suggest medical treatment
- Determine regulatory reportability
- Replace enterprise pharmacovigilance systems
- Make any clinical or regulatory decisions
- Store or infer real patient identifiers or PII

This is a training prototype using **synthetic, fictional data only**.

---

## Architecture

### Tech Stack

| Layer | Technology |
|---|---|
| UI | Python 3.10+, Streamlit |
| Persistence | SQLite (local only) |
| Testing | pytest |
| Validation | Pydantic v2 |
| RAG - Sparse | BM25 (rank_bm25) |
| RAG - Dense | Sentence-Transformers bi-encoder |
| RAG - Reranker | Cross-Encoder (sentence-transformers) |

### Directory Layout

```
pharma-safety-intake-tracker/
├── CLAUDE.md
├── app.py                  # Streamlit entry point
├── requirements.txt
├── db/
│   ├── __init__.py
│   └── database.py         # SQLite init & queries
├── models/
│   ├── __init__.py
│   └── schemas.py          # Pydantic schemas + validators
├── services/
│   ├── __init__.py
│   ├── audit.py            # Immutable audit log writer
│   ├── reference.py        # REF-YYYY-XXXX generator
│   ├── workflow.py         # Status lifecycle enforcement
│   ├── rag/
│   │   ├── __init__.py
│   │   ├── bm25_retriever.py
│   │   ├── dense_retriever.py
│   │   ├── rrf.py
│   │   └── reranker.py
│   └── agent/
│       ├── __init__.py
│       ├── router.py       # Semantic intent router
│       ├── tools.py        # Pydantic-validated tool definitions
│       ├── memory.py       # Short-term ReAct + long-term SQLite
│       └── circuit_breaker.py
├── tests/
│   ├── __init__.py
│   ├── test_schemas.py
│   ├── test_reference.py
│   ├── test_workflow.py
│   ├── test_audit.py
│   ├── test_rag.py
│   └── test_circuit_breaker.py
└── .claude/
    ├── settings.json       # Governance hooks
    └── skills/
        └── pharma-intake-review/
            └── SKILL.md
```

---

## Milestone Plan

Build incrementally. Each milestone must pass `pytest` before proceeding.

| Milestone | Scope |
|---|---|
| A | Skeleton Setup — project structure, requirements.txt, DB init, reference generator |
| B | Intake Form & Schemas — Streamlit form, Pydantic models, field validation |
| C | Validation & Persistence — full DB CRUD, audit log, error messages |
| D | Dashboard & Workflow Lifecycle — table view, filters, status transitions, HITL gate |
| E | Hybrid RAG Pipeline — BM25 + dense retrieval + RRF + cross-encoder reranker |
| F | Agentic Workflow — semantic router, tool validation, dual-memory, circuit breaker |

---

## Coding Rules

1. **No PII, ever.** Audit logs must exclude user descriptions and sensitive fields.
2. **Pydantic for all schemas.** Use strict validators; batch_id must match `^LOT-\d{5}$`.
3. **Status transitions are enforced.** Only `New → In Review → Closed` is legal. No skips.
4. **HITL gate is mandatory.** `In Review → Closed` requires explicit recorded approval.
5. **SQLite only.** No cloud, no external APIs, no remote databases.
6. **Unique reference IDs.** Format: `REF-YYYY-XXXX` (zero-padded sequential per year).
7. **Immutable audit rows.** Audit records are INSERT-only; no UPDATE or DELETE on audit table.
8. **Circuit breaker threshold.** Halt agent after 2 consecutive identical invalid tool calls.
9. **RAG score threshold.** Cross-encoder must score ≥ 0.40; pass only top 3–5 chunks to LLM.
10. **BM25 params.** k1 between 1.2–1.5, b = 0.75.
11. **Chunk size.** 512-token chunks, 64-token overlap for dense retrieval.
12. **RRF constant.** k = 60, fuse top-50 from each retriever.

---

## Testing Conventions

- All tests live in `tests/`.
- Test files mirror source modules: `test_schemas.py` tests `models/schemas.py`.
- Use `pytest` with no external dependencies beyond the stack above.
- Each milestone must have at least one passing test before the next begins.
- Tests use **fictional/synthetic data only** — no real product names, batch numbers, or descriptions referencing real incidents.

---

## Governance Hook

A `PostToolUse` hook is registered in `.claude/settings.json` to log every file-edit event to
`.claude/audit_hook.log`. Payloads logged: timestamp, tool name, file path modified. Payloads
**excluded**: file contents, user descriptions, any field matching sensitive column names.

---

## Review Skill

`.claude/skills/pharma-intake-review/SKILL.md` contains checklists for:
- Data minimization (no PII leakage)
- Error handling completeness
- Auditability (every state change logged)
- Test coverage per module

---

## Safe-Harbor Disclaimer (embed in UI footer)

> "This system processes fictional, synthetic data for training purposes only. It does not assess
> causality, recommend treatment, determine reportability, or replace any pharmacovigilance system."
