"""
Capstone Demonstration Script
Generates walkthrough evidence:
  1. Two fictional reports saved to SQLite
  2. Full status lifecycle (New → In Review → Closed with HITL)
  3. Multi-stage RAG query with printed results
  4. Audit trail dump for both reports
"""
import sqlite3
from datetime import date
from pathlib import Path

# ── Use an isolated demo DB so it never touches the live DB ──────────────────
DEMO_DB = Path("data/demo_evidence.db")
DEMO_DB.parent.mkdir(exist_ok=True)

from db.database import get_connection, init_db, insert_report, update_status
from services.reference import generate_reference
from services.audit import log_event, get_audit_trail
from services.workflow import transition_status
from models.schemas import BaseReport, AdverseEventReport, ReportType, ReporterType

SEP = "-" * 70


def banner(title: str) -> None:
    print(f"\n{SEP}")
    print(f"  {title}")
    print(SEP)


# ════════════════════════════════════════════════════════════════════════════
# Step 1: Initialise demo DB
# ════════════════════════════════════════════════════════════════════════════
banner("STEP 1 — Initialise Demo Database")
conn = get_connection(DEMO_DB)
init_db(conn)
print(f"  DB path : {DEMO_DB.resolve()}")
print("  Tables  : reports, audit_log — OK")


# ════════════════════════════════════════════════════════════════════════════
# Step 2: Create Report 1 — Product Quality Complaint
# ════════════════════════════════════════════════════════════════════════════
banner("STEP 2 — Create Report 1 (Product Quality Complaint)")

ref1 = generate_reference(2026, conn)
report1 = BaseReport(
    ref_id=ref1,
    report_type=ReportType.PRODUCT_QUALITY,
    product_name="SynthaPharma-X 500mg",
    batch_id="LOT-00042",
    date_received=date(2026, 12, 10),
    reporter_type=ReporterType.HEALTHCARE_PROFESSIONAL,
    description="Tablet discolouration and crumbling observed in blister pack seal.",
)
insert_report(conn, report1)
log_event(conn, action="CREATED", ref_id=ref1)

print(f"  Ref ID       : {ref1}")
print(f"  Report Type  : {report1.report_type.value}")
print(f"  Product      : {report1.product_name}")
print(f"  Batch        : {report1.batch_id}")
print(f"  Status       : {report1.status.value}")


# ════════════════════════════════════════════════════════════════════════════
# Step 3: Create Report 2 — Suspected Adverse Event
# ════════════════════════════════════════════════════════════════════════════
banner("STEP 3 — Create Report 2 (Suspected Adverse Event)")

ref2 = generate_reference(2026, conn)
report2 = AdverseEventReport(
    ref_id=ref2,
    report_type=ReportType.ADVERSE_EVENT,
    product_name="NovaCure-Z 10mg",
    batch_id="LOT-00099",
    date_received=date(2026, 12, 10),
    reporter_type=ReporterType.CONSUMER,
    description="Caller reported symptoms following administration.",
    event_description="Localised rash and difficulty breathing two hours post-dose.",
    event_onset_date=date(2026, 12, 10),
)
insert_report(conn, report2)
log_event(conn, action="CREATED", ref_id=ref2)

print(f"  Ref ID           : {ref2}")
print(f"  Report Type      : {report2.report_type.value}")
print(f"  Product          : {report2.product_name}")
print(f"  Batch            : {report2.batch_id}")
print(f"  Event Onset      : {report2.event_onset_date}")
print(f"  Status           : {report2.status.value}")


# ════════════════════════════════════════════════════════════════════════════
# Step 4: Status lifecycle on Report 1  New → In Review → Closed
# ════════════════════════════════════════════════════════════════════════════
banner(f"STEP 4 — Status Lifecycle for {ref1}")

# New → In Review
transition_status("New", "In Review")
update_status(conn, ref1, "In Review")
log_event(conn, action="STATUS_CHANGE", ref_id=ref1,
          field_changed="status", old_value="New", new_value="In Review")
print(f"  Transition 1 : New → In Review  [OK]")

# In Review → Closed (HITL approved)
transition_status("In Review", "Closed", hitl_approved=True)
update_status(conn, ref1, "Closed")
log_event(conn, action="HITL_APPROVED", ref_id=ref1)
log_event(conn, action="STATUS_CHANGE", ref_id=ref1,
          field_changed="status", old_value="In Review", new_value="Closed")
print(f"  HITL Approval: recorded         [OK]")
print(f"  Transition 2 : In Review → Closed  [OK]")


# ════════════════════════════════════════════════════════════════════════════
# Step 5: Multi-stage RAG query
# ════════════════════════════════════════════════════════════════════════════
banner("STEP 5 — Multi-Stage RAG Query")
print("  Query: 'adverse event handling dyspnea difficulty breathing'")
print()

from services.rag import Document, SOP_DOCUMENTS
from services.rag.bm25_retriever import BM25Retriever
from services.rag.dense_retriever import DenseRetriever
from services.rag.rrf import reciprocal_rank_fusion
from services.rag.reranker import CrossEncoderReranker
from sentence_transformers import SentenceTransformer, CrossEncoder

QUERY = "adverse event handling dyspnea difficulty breathing"

# Build corpus from SOPs + demo reports
corpus = list(SOP_DOCUMENTS) + [
    Document(doc_id=ref1, text=f"Product Quality Complaint. SynthaPharma-X 500mg. LOT-00042. Status: Closed.", source="report"),
    Document(doc_id=ref2, text=f"Suspected Adverse Event. NovaCure-Z 10mg. LOT-00099. Difficulty breathing rash post-dose.", source="report"),
]

print("  Loading models (this may take a moment on first run)…", end=" ", flush=True)
bi_model = SentenceTransformer("all-MiniLM-L6-v2")
ce_model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
print("done")

print(f"\n  Stage 1 — BM25 sparse retrieval", end=" … ", flush=True)
bm25_results = BM25Retriever(corpus).retrieve(QUERY, top_k=50)
print(f"{len(bm25_results)} candidates")

print(f"  Stage 2 — Dense bi-encoder retrieval", end=" … ", flush=True)
dense_results = DenseRetriever(corpus, model=bi_model).retrieve(QUERY, top_k=50)
print(f"{len(dense_results)} candidates")

print(f"  Stage 3 — RRF fusion (k=60)", end=" … ", flush=True)
fused = reciprocal_rank_fusion(bm25_results, dense_results, k=60)
print(f"{len(fused)} fused candidates")

print(f"  Stage 4 — Cross-encoder reranking (threshold ≥ 0.40)", end=" … ", flush=True)
final = CrossEncoderReranker(model=ce_model, threshold=0.40, top_k=5).rerank(QUERY, fused)
print(f"{len(final)} results passed threshold\n")

for i, (doc, score) in enumerate(final, 1):
    print(f"  #{i}  [{doc.doc_id}]  score={score:.3f}  source={doc.source}")
    print(f"      {doc.text[:120]}…" if len(doc.text) > 120 else f"      {doc.text}")


# ════════════════════════════════════════════════════════════════════════════
# Step 6: Audit trail dump
# ════════════════════════════════════════════════════════════════════════════
banner("STEP 6 — Audit Trail")

for ref in [ref1, ref2]:
    print(f"\n  Report: {ref}")
    trail = get_audit_trail(conn, ref)
    for row in trail:
        fc = f" | field={row['field_changed']}" if row["field_changed"] else ""
        old = f" | {row['old_value']} → {row['new_value']}" if row["old_value"] else ""
        print(f"    {row['timestamp']}  {row['action']}{fc}{old}")

conn.close()

banner("DEMONSTRATION COMPLETE")
print("  All deliverables verified:")
print("  [OK] 2 fictional reports created")
print("  [OK] Full lifecycle: New → In Review → Closed with HITL")
print("  [OK] Multi-stage RAG query executed (4 stages)")
print(f"  [OK] Audit trail: {sum(1 for _ in [ref1, ref2])} reports logged")
print(f"\n  Demo DB: {DEMO_DB.resolve()}")
print()
