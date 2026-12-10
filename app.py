import streamlit as st
from datetime import date
from typing import TypedDict

import pandas as pd

from db.database import get_connection, init_db, insert_report, list_reports, get_report_by_ref, update_status
from models.schemas import ReportType, ReporterType, ReportStatus
from services.audit import log_event, get_audit_trail
from services.workflow import transition_status, next_status, WorkflowError

st.set_page_config(page_title="Pharma Safety Intake & Triage Tracker", layout="wide")

# Initialise DB on every cold start
_conn = get_connection()
init_db(_conn)
_conn.close()

DISCLAIMER = (
    "This system processes fictional, synthetic data for training purposes only. "
    "It does not assess causality, recommend treatment, determine reportability, "
    "or replace any pharmacovigilance system."
)


class _AgentResult(TypedDict):
    route: str
    thought: str
    action: str
    observation: str
    response: str
    error: "str | None"


def _build_rag_corpus() -> list:
    """Build document corpus from SOPs + all reports in DB."""
    from services.rag import Document, SOP_DOCUMENTS
    conn = get_connection()
    try:
        rows = list_reports(conn)
    finally:
        conn.close()
    return list(SOP_DOCUMENTS) + [
        Document(
            doc_id=r["ref_id"],
            text=(
                f"Reference: {r['ref_id']}. Type: {r['report_type']}. "
                f"Product: {r['product_name']}. Batch: {r['batch_id']}. "
                f"Status: {r['status']}. Received: {r['date_received']}."
            ),
            source="report",
        )
        for r in rows
    ]


# ── Sidebar navigation ────────────────────────────────────────────────────────
st.sidebar.title("Navigation")
page = st.sidebar.radio(
    "Go to",
    ["Home", "New Report", "Dashboard", "RAG Query", "Agent"],
    index=0,
)

# ── Home ──────────────────────────────────────────────────────────────────────
if page == "Home":
    st.title("Pharma Safety Intake & Triage Tracker")
    st.info(
        "Use the sidebar to navigate between **New Report**, **Dashboard**, "
        "and **RAG Query** pages."
    )

# ── New Report ────────────────────────────────────────────────────────────────
elif page == "New Report":
    st.title("New Safety Report")
    st.markdown("Complete all mandatory fields marked with **\\***.")

    # Outside the form so changing it immediately shows/hides the AE section
    report_type = st.selectbox(
        "Report Type *",
        [rt.value for rt in ReportType],
    )
    ae_section = report_type == ReportType.ADVERSE_EVENT.value

    with st.form("intake_form", clear_on_submit=False):
        col1, col2 = st.columns(2)
        with col1:
            product_name = st.text_input("Product Name *")
            date_received = st.date_input("Date Received *", value=date.today())
        with col2:
            batch_id = st.text_input("Batch / Lot Number * (format: LOT-XXXXX)")
            reporter_type = st.selectbox(
                "Reporter Type *",
                [rt.value for rt in ReporterType],
            )

        description = st.text_area("Description *", height=120)

        st.divider()
        if ae_section:
            st.subheader("Adverse Event Details")
            st.caption(
                "No real patient identifiers should be entered. "
                "Use fictional/synthetic data only."
            )
            event_description = st.text_area("Event Description *", height=100)
            event_onset_date = st.date_input("Event Onset Date *", value=date.today())
        else:
            event_description = ""
            event_onset_date = None

        submitted = st.form_submit_button("Validate & Preview")

    if submitted:
        from pydantic import ValidationError
        from models.schemas import BaseReport, AdverseEventReport
        from services.reference import generate_reference

        errors = []

        required = {
            "Product Name": product_name,
            "Batch / Lot Number": batch_id,
            "Description": description,
        }
        if ae_section:
            required["Event Description"] = event_description

        for label, val in required.items():
            if not val.strip():
                errors.append(f"**{label}** is required.")

        if errors:
            for e in errors:
                st.error(e)
        else:
            try:
                conn = get_connection()
                try:
                    ref_id = generate_reference(date_received.year, conn)

                    payload = dict(
                        ref_id=ref_id,
                        report_type=report_type,
                        product_name=product_name,
                        batch_id=batch_id,
                        date_received=date_received,
                        reporter_type=reporter_type,
                        description=description,
                    )

                    if ae_section:
                        report = AdverseEventReport(
                            **payload,
                            event_description=event_description,
                            event_onset_date=event_onset_date,
                        )
                    else:
                        report = BaseReport(**payload)

                    insert_report(conn, report)
                    log_event(conn, action="CREATED", ref_id=ref_id)
                finally:
                    conn.close()

                st.success(f"Report saved. Reference ID: **{report.ref_id}**")
                with st.expander("View saved record"):
                    st.json(report.model_dump(mode="json"))

            except ValidationError as exc:
                for err in exc.errors():
                    field = " → ".join(str(x) for x in err["loc"])
                    st.error(f"**{field}**: {err['msg']}")
            except Exception as exc:
                st.error(f"Unexpected error: {exc}")

# ── Dashboard ─────────────────────────────────────────────────────────────────
elif page == "Dashboard":
    st.title("Report Dashboard")

    conn = get_connection()
    try:
        # ── Filters ──
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            status_filter = st.selectbox(
                "Filter by Status",
                ["All", "New", "In Review", "Closed"],
            )
        with col_f2:
            type_filter = st.selectbox(
                "Filter by Report Type",
                ["All"] + [rt.value for rt in ReportType],
            )

        sf = None if status_filter == "All" else status_filter
        tf = None if type_filter == "All" else type_filter

        all_reports = list_reports(conn)
        filtered = list_reports(conn, status_filter=sf, type_filter=tf)

        # ── Metrics ──
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total", len(all_reports))
        m2.metric("New", sum(1 for r in all_reports if r["status"] == "New"))
        m3.metric("In Review", sum(1 for r in all_reports if r["status"] == "In Review"))
        m4.metric("Closed", sum(1 for r in all_reports if r["status"] == "Closed"))

        # ── Table ──
        DISPLAY_COLS = ["ref_id", "report_type", "product_name", "batch_id",
                        "date_received", "status", "created_at"]
        if filtered:
            df = pd.DataFrame([dict(r) for r in filtered])[DISPLAY_COLS]
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No reports match the current filters.")

        # ── Status Transition ──
        st.divider()
        st.subheader("Status Transition")

        active = [r for r in all_reports if r["status"] != "Closed"]
        if not active:
            st.info("All reports are closed — no transitions available.")
        else:
            ref_options = [r["ref_id"] for r in active]
            selected_ref = st.selectbox("Select report to manage", ref_options)
            row = get_report_by_ref(conn, selected_ref)
            current = row["status"]
            next_st = next_status(current)

            st.write(f"Current status: **{current}**")

            if next_st is None:
                st.info("This report is in a terminal state.")
            else:
                st.write(f"Next valid transition: **{current} → {next_st}**")

                hitl_approved = False
                if next_st == "Closed":
                    st.warning(
                        "Closing a report requires HITL compliance approval. "
                        "Check the box below to confirm before proceeding."
                    )
                    hitl_approved = st.checkbox(
                        "I confirm HITL compliance approval for closing this report."
                    )

                btn_disabled = (next_st == "Closed" and not hitl_approved)
                if st.button(
                    f"Transition to '{next_st}'",
                    disabled=btn_disabled,
                    type="primary",
                ):
                    try:
                        transition_status(current, next_st, hitl_approved=hitl_approved)
                        update_status(conn, selected_ref, next_st)
                        log_event(
                            conn, action="STATUS_CHANGE", ref_id=selected_ref,
                            field_changed="status",
                            old_value=current, new_value=next_st,
                        )
                        if hitl_approved:
                            log_event(conn, action="HITL_APPROVED", ref_id=selected_ref)
                        st.success(f"**{selected_ref}** transitioned to **{next_st}**.")
                        st.rerun()
                    except WorkflowError as exc:
                        st.error(str(exc))

        # ── Audit Trail ──
        st.divider()
        st.subheader("Audit Trail")
        audit_ref = st.selectbox(
            "View audit trail for",
            [r["ref_id"] for r in all_reports],
            key="audit_select",
        )
        if audit_ref:
            trail = get_audit_trail(conn, audit_ref)
            if trail:
                audit_df = pd.DataFrame([dict(t) for t in trail])[
                    ["timestamp", "action", "ref_id", "field_changed", "old_value", "new_value"]
                ]
                st.dataframe(audit_df, use_container_width=True, hide_index=True)
            else:
                st.info("No audit entries yet for this report.")

    finally:
        conn.close()

# ── RAG Query ─────────────────────────────────────────────────────────────────
elif page == "RAG Query":
    from sentence_transformers import SentenceTransformer, CrossEncoder
    from services.rag.bm25_retriever import BM25Retriever
    from services.rag.dense_retriever import DenseRetriever
    from services.rag.rrf import reciprocal_rank_fusion
    from services.rag.reranker import CrossEncoderReranker

    st.title("RAG Knowledge Query")
    st.caption(
        "4-stage hybrid retrieval: BM25 → Dense Bi-Encoder → RRF Fusion → Cross-Encoder Reranking"
    )

    @st.cache_resource(show_spinner="Loading bi-encoder model…")
    def _load_biencoder():
        return SentenceTransformer("all-MiniLM-L6-v2")

    @st.cache_resource(show_spinner="Loading cross-encoder model…")
    def _load_crossencoder():
        return CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

    query = st.text_input(
        "Enter your query",
        placeholder="e.g. What are the steps for handling a suspected anaphylaxis report?",
    )
    run = st.button("Run Query", type="primary", disabled=not query.strip())

    if run and query.strip():
        corpus = _build_rag_corpus()
        if not corpus:
            st.warning("No documents in corpus yet. Save some reports first.")
        else:
            bi_model = _load_biencoder()
            ce_model = _load_crossencoder()

            with st.spinner("Stage 1: BM25 sparse retrieval…"):
                bm25_results = BM25Retriever(corpus).retrieve(query, top_k=50)

            with st.spinner("Stage 2: Dense bi-encoder retrieval…"):
                dense_results = DenseRetriever(corpus, model=bi_model).retrieve(query, top_k=50)

            with st.spinner("Stage 3: RRF fusion…"):
                fused = reciprocal_rank_fusion(bm25_results, dense_results, k=60)

            with st.spinner("Stage 4: Cross-encoder reranking…"):
                final = CrossEncoderReranker(model=ce_model, threshold=0.40, top_k=5).rerank(
                    query, fused
                )

            # ── Results ──
            st.divider()
            if final:
                st.success(f"**{len(final)} chunk(s)** passed the relevance threshold (≥ 0.40).")
                for rank, (doc, score) in enumerate(final, 1):
                    with st.expander(
                        f"#{rank}  |  {doc.doc_id}  |  score: {score:.3f}  |  source: {doc.source}",
                        expanded=(rank == 1),
                    ):
                        st.write(doc.text)
            else:
                st.warning("No chunks passed the cross-encoder relevance threshold (0.40).")

            with st.expander("Stage details"):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**BM25 candidates:** {len(bm25_results)}")
                    st.write(f"**Dense candidates:** {len(dense_results)}")
                with col2:
                    st.write(f"**After RRF fusion:** {len(fused)}")
                    st.write(f"**After reranking (≥0.40):** {len(final)}")

# ── Agent ─────────────────────────────────────────────────────────────────────
elif page == "Agent":
    import re as _re
    from pydantic import ValidationError as _VE
    from sentence_transformers import SentenceTransformer, CrossEncoder
    from services.agent.router import route, RouteType
    from services.agent.memory import ShortTermMemory, LongTermMemory
    from services.agent.circuit_breaker import CircuitBreaker
    from services.agent.tools import SubmitIntakeReportArgs, UpdateStatusArgs
    from services.rag.bm25_retriever import BM25Retriever
    from services.rag.dense_retriever import DenseRetriever
    from services.rag.rrf import reciprocal_rank_fusion
    from services.rag.reranker import CrossEncoderReranker

    st.title("Agent Interface")
    st.caption("5-step control plane: Type-Safe Validation → Dual Memory → Semantic Router → HITL Gate → Circuit Breaker")

    # ── Session state ──
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "stm" not in st.session_state:
        st.session_state.stm = ShortTermMemory()
    if "cb" not in st.session_state:
        st.session_state.cb = CircuitBreaker()

    # ── Circuit breaker status bar ──
    cb: CircuitBreaker = st.session_state.cb
    cb_col1, cb_col2 = st.columns([4, 1])
    with cb_col1:
        if cb.is_tripped:
            st.error(f"Circuit Breaker TRIPPED — {cb.consecutive_failures} consecutive identical invalid calls. Reset to continue.")
        else:
            st.success(f"Circuit Breaker: Active ({cb.consecutive_failures}/{CircuitBreaker.MAX_FAILURES} failures)")
    with cb_col2:
        if st.button("Reset CB"):
            cb.reset()
            st.session_state.stm.clear()
            st.rerun()

    # ── Cached models ──
    @st.cache_resource(show_spinner="Loading bi-encoder…")
    def _agent_biencoder():
        return SentenceTransformer("all-MiniLM-L6-v2")

    @st.cache_resource(show_spinner="Loading cross-encoder…")
    def _agent_crossencoder():
        return CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

    def _run_rag(query: str) -> str:
        corpus = _build_rag_corpus()
        bi = _agent_biencoder()
        ce = _agent_crossencoder()
        bm25_r = BM25Retriever(corpus).retrieve(query, top_k=50)
        dense_r = DenseRetriever(corpus, model=bi).retrieve(query, top_k=50)
        fused = reciprocal_rank_fusion(bm25_r, dense_r, k=60)
        final = CrossEncoderReranker(model=ce, threshold=0.40, top_k=5).rerank(query, fused)
        if not final:
            return "No relevant documents found above the confidence threshold."
        lines = [f"**{i+1}.** [{doc.doc_id}] (score {s:.2f})\n> {doc.text[:200]}…"
                 for i, (doc, s) in enumerate(final)]
        return "\n\n".join(lines)

    def _handle_message(query: str) -> _AgentResult:
        """Execute one agent turn. Returns ReAct trace + response."""
        route_type = route(query)

        # ── Route 1: Direct ──
        if route_type == RouteType.DIRECT:
            thought = "Simple greeting/help request — no tool needed."
            action = "DIRECT_RESPONSE"
            response = (
                "Hello! I can help with:\n"
                "- **Knowledge queries** — ask anything about SOPs or past reports\n"
                "- **Status updates** — e.g. *Update REF-2026-0001 to In Review*\n"
                "- **New reports** — say *new report* to be directed to the form"
            )
            observation = "Greeting dispatched."
            st.session_state.stm.add_step(thought, action, observation)
            cb.record_success()
            return {"route": route_type, "thought": thought, "action": action,
                    "observation": observation, "response": response, "error": None}

        # ── Route 2: Intake ──
        if route_type == RouteType.INTAKE:
            thought = "User wants to submit a new report. Direct to intake form page."
            action = "INTAKE_FORM_TOOL"
            batch_match = _re.search(r"\b[Ll][Oo][Tt]-?\d+\b", query)
            if batch_match:
                raw_batch = batch_match.group(0)
                try:
                    args = SubmitIntakeReportArgs(
                        report_type="Product Quality Complaint",
                        product_name="Unknown",
                        batch_id=raw_batch,
                        date_received="2026-01-01",
                        reporter_type="Consumer",
                        description="Parsed from agent command.",
                    )
                    observation = f"Batch ID auto-repaired to: {args.batch_id}. Use New Report page to complete all fields."
                    cb.record_success()
                except _VE as exc:
                    err_msg = exc.errors()[0]["msg"]
                    observation = f"Validation error: {err_msg}"
                    tripped = cb.record_failure("submit_intake_report", raw_batch)
                    if tripped:
                        observation += " ⚡ Circuit breaker TRIPPED."
            else:
                observation = "No batch ID detected. Use the **New Report** page to complete all fields."
                cb.record_success()
            response = f"To submit a report, use the **New Report** page from the sidebar.\n\n_{observation}_"
            st.session_state.stm.add_step(thought, action, observation)
            return {"route": route_type, "thought": thought, "action": action,
                    "observation": observation, "response": response, "error": None}

        # ── Route 3: Status ──
        if route_type == RouteType.STATUS:
            thought = "User wants a status transition. Parsing ref_id and new_status."
            action = "STATUS_WORKFLOW_MANAGER"
            ref_match = _re.search(r"\bREF-\d{4}-\d{4}\b", query, _re.IGNORECASE)
            status_map = {"in review": "In Review", "inreview": "In Review",
                          "closed": "Closed", "close": "Closed", "new": "New"}
            q_low = query.lower()
            detected_status = next((v for k, v in status_map.items() if k in q_low), None)
            ref_id = ref_match.group(0).upper() if ref_match else None

            try:
                args = UpdateStatusArgs(
                    ref_id=ref_id or "MISSING",
                    new_status=detected_status or "MISSING",
                )
            except _VE as exc:
                err_msg = "; ".join(e["msg"] for e in exc.errors())
                sig = f"{ref_id}:{detected_status}"
                tripped = cb.record_failure("update_status", sig)
                observation = f"Validation error: {err_msg}"
                if tripped:
                    observation += " ⚡ Circuit breaker TRIPPED."
                st.session_state.stm.add_step(thought, action, observation)
                return {"route": route_type, "thought": thought, "action": action,
                        "observation": observation, "response": observation, "error": err_msg}

            # Execute transition
            conn = get_connection()
            try:
                ltm = LongTermMemory(conn)
                row = ltm.get_report(args.ref_id)
                if not row:
                    observation = f"Report {args.ref_id} not found."
                    cb.record_failure("update_status", f"{args.ref_id}:{args.new_status}")
                    st.session_state.stm.add_step(thought, action, observation)
                    return {"route": route_type, "thought": thought, "action": action,
                            "observation": observation, "response": observation, "error": observation}
                current = row["status"]

                # HITL gate: closing requires explicit confirmation keyword in the message
                hitl_approved = False
                if args.new_status == "Closed":
                    hitl_approved = any(kw in q_low for kw in ("confirm", "hitl", "approve"))
                    if not hitl_approved:
                        observation = (
                            "HITL gate: Closing a report requires explicit confirmation. "
                            "Re-send with 'HITL approved' or 'confirm close' in your message."
                        )
                        cb.record_success()
                        st.session_state.stm.add_step(thought, action, observation)
                        return {"route": route_type, "thought": thought, "action": action,
                                "observation": observation,
                                "response": f"⚠️ {observation}", "error": None}

                try:
                    transition_status(current, args.new_status, hitl_approved=hitl_approved)
                    update_status(conn, args.ref_id, args.new_status)
                    log_event(conn, action="STATUS_CHANGE", ref_id=args.ref_id,
                              field_changed="status", old_value=current, new_value=args.new_status)
                    if hitl_approved:
                        log_event(conn, action="HITL_APPROVED", ref_id=args.ref_id)
                    observation = f"Transitioned {args.ref_id}: {current} → {args.new_status}."
                    cb.record_success()
                    response = f"✅ {observation}"
                except WorkflowError as exc:
                    observation = str(exc)
                    cb.record_failure("update_status", f"{args.ref_id}:{args.new_status}")
                    response = f"❌ {observation}"
            finally:
                conn.close()
            st.session_state.stm.add_step(thought, action, observation)
            return {"route": route_type, "thought": thought, "action": action,
                    "observation": observation, "response": response, "error": None}

        # ── Route 4: RAG ──
        thought = "Knowledge/historical query detected. Running hybrid RAG pipeline."
        action = "HYBRID_RAG"
        with st.spinner("Running RAG pipeline…"):
            rag_response = _run_rag(query)
        observation = f"RAG returned: {rag_response[:80]}…"
        st.session_state.stm.add_step(thought, action, observation)
        cb.record_success()
        return {"route": route_type, "thought": thought, "action": action,
                "observation": observation, "response": rag_response, "error": None}

    # ── Chat display ──
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("trace"):
                with st.expander("ReAct trace"):
                    for step in msg["trace"]:
                        st.markdown(f"**Thought:** {step.thought}")
                        st.markdown(f"**Action:** `{step.action}`")
                        st.markdown(f"**Observation:** {step.observation}")
                        st.divider()

    # ── Chat input ──
    if prompt := st.chat_input(
        "Ask a question or give a command…",
        disabled=cb.is_tripped,
    ):
        with st.chat_message("user"):
            st.markdown(prompt)
        st.session_state.chat_history.append({"role": "user", "content": prompt})

        st.session_state.stm.clear()
        result = _handle_message(prompt)
        trace = st.session_state.stm.get_trace()

        with st.chat_message("assistant"):
            st.markdown(f"**Route:** `{result['route']}`")
            st.markdown(result["response"])
            if trace:
                with st.expander("ReAct trace"):
                    for step in trace:
                        st.markdown(f"**Thought:** {step.thought}")
                        st.markdown(f"**Action:** `{step.action}`")
                        st.markdown(f"**Observation:** {step.observation}")
                        st.divider()

        st.session_state.chat_history.append({
            "role": "assistant",
            "content": f"**Route:** `{result['route']}`\n\n{result['response']}",
            "trace": trace,
        })
        st.rerun()

# ── Footer ────────────────────────────────────────────────────────────────────
st.divider()
st.caption(DISCLAIMER)
