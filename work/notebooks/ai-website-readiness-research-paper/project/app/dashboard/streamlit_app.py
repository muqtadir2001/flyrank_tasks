"""Optional Streamlit interactive dashboard for standalone Python deployment."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import load_settings
from app.database.db_manager import DatabaseManager
from app.ml.pipeline import predict_from_saved_model
from app.pipeline import run_website_audit
from app.reports.exporter import export_run_to_csv, export_run_to_pdf


st.set_page_config(
    page_title="AI Website Readiness & Search Visibility",
    layout="wide",
)

st.title("AI-Powered Website Readiness & Generative Search Visibility System")
st.caption(
    "Research Note: Technical readiness scores evaluate crawlability, structured data, and extractability. "
    "They do not guarantee citation by external AI answer engines."
)

settings = load_settings()
db = DatabaseManager(settings.database.sqlite_path, settings.database.enable_foreign_keys)
db.initialize_database()
model_path = PROJECT_ROOT / "models" / "extractability_lr_model.json"

with st.sidebar:
    st.header("Run New Audit")
    target_url = st.text_input("Website URL", placeholder="https://example.com")
    max_depth = st.slider("Max Crawl Depth", 0, 4, 2)
    max_pages = st.slider("Max Pages", 1, 50, 10)
    run_btn = st.button("Start Website Audit", type="primary")

if run_btn and target_url.strip():
    progress_bar = st.progress(0)
    status_box = st.empty()

    def _on_progress(ev: dict) -> None:
        if ev.get("event") == "crawl_progress":
            proc = int(ev.get("processed", 0))
            cap = max(1, int(ev.get("max_pages", 1)))
            progress_bar.progress(min(1.0, proc / cap))
            status_box.text(f"Crawling {ev.get('url')} ({ev.get('status')})")

    report = run_website_audit(
        seed_url=target_url.strip(),
        max_depth=max_depth,
        max_pages=max_pages,
        progress_callback=_on_progress,
    )
    st.session_state["selected_run_id"] = report["run"]["run_id"]
    st.success(f"Audit completed: {report['run']['run_id']}")

runs = db.list_audit_runs(limit=30)
if not runs:
    st.info("No audit runs recorded yet. Submit a URL in the sidebar to begin.")
    st.stop()

run_ids = [r["run_id"] for r in runs]
default_idx = 0
if st.session_state.get("selected_run_id") in run_ids:
    default_idx = run_ids.index(st.session_state["selected_run_id"])

selected_run_id = st.selectbox(
    "Historical Audit Runs",
    options=run_ids,
    index=default_idx,
    format_func=lambda rid: next(
        f"{r['domain']} ({r['run_id']}) - Score: {r['overall_readiness_score']}"
        for r in runs
        if r["run_id"] == rid
    ),
)

report = db.get_full_run_report(selected_run_id)
if report:
    run = report["run"]
    pages = report["pages"]

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Overall Readiness", f"{run['overall_readiness_score'] or 'N/A'} / 100")
    c2.metric("Discovered URLs", run["pages_discovered"])
    c3.metric("Audited Pages", run["pages_audited"])
    c4.metric("Failed Pages", run["pages_failed"])
    c5.metric("Filtered Pages", run["pages_filtered"])

    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Download CSV Report",
        data=export_run_to_csv(report),
        file_name=f"{selected_run_id}.csv",
        mime="text/csv",
    )
    dl2.download_button(
        "Download PDF Report",
        data=export_run_to_pdf(report),
        file_name=f"{selected_run_id}.pdf",
        mime="application/pdf",
    )

    df = pd.DataFrame(pages)
    if not df.empty:
        avail = df[df["is_available"] == 1]
        if not avail.empty:
            cat_means = {
                "Technical (25)": avail["technical_accessibility_score"].mean(),
                "Structured Data (20)": avail["structured_data_quality_score"].mean(),
                "Extractability (25)": avail["content_extractability_score"].mean(),
                "Citation Quality (15)": avail["information_citation_quality_score"].mean(),
                "AI Policy (15)": avail["ai_crawler_policy_score"].mean(),
            }
            fig = px.bar(
                x=list(cat_means.keys()),
                y=list(cat_means.values()),
                labels={"x": "Category", "y": "Mean Score"},
                title="Category-Wise Readiness Breakdown",
            )
            st.plotly_chart(fig, use_container_width=True)

        st.subheader("Page-Level Analysis")
        st.dataframe(
            df[
                [
                    "url",
                    "status",
                    "http_status_code",
                    "overall_score",
                    "confidence_index",
                    "extracted_word_count",
                    "json_ld_valid_count",
                ]
            ],
            use_container_width=True,
        )

        selected_page_url = st.selectbox("Inspect Page Details", [p["url"] for p in pages])
        page_obj = next(p for p in pages if p["url"] == selected_page_url)
        if page_obj.get("is_available") and model_path.exists():
            pred = predict_from_saved_model(page_obj, model_path)
            st.write("ML Extractability Prediction:", pred)
        st.write("Deductions & Evidence:", page_obj.get("deductions"))
        st.write("Recommendations:", page_obj.get("recommendations"))
