"""Optional FastAPI service exposing audit, export, ML prediction, and observation APIs."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from app.config import PROJECT_ROOT, load_settings
from app.database.db_manager import DatabaseManager
from app.ml.citation_protocol import log_citation_observation
from app.ml.pipeline import predict_from_saved_model
from app.pipeline import run_website_audit
from app.reports.exporter import export_run_to_csv, export_run_to_pdf


app = FastAPI(
    title="AI Website Readiness & Generative Search Visibility API",
    version="1.0.0",
)


class AuditRequest(BaseModel):
    url: str
    max_depth: int = Field(default=2, ge=0, le=5)
    max_pages: int = Field(default=15, ge=1, le=100)


class CitationObservationRequest(BaseModel):
    page_url: str
    domain: str
    query_text: str
    ai_platform: str
    model_identifier: str
    retrieved_in_search: int = Field(ge=0, le=1)
    cited_in_answer: int = Field(ge=0, le=1)
    readiness_score_at_observation: Optional[float] = None
    run_number: int = Field(default=1, ge=1)
    notes: Optional[str] = None


def _get_db() -> DatabaseManager:
    cfg = load_settings()
    db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
    db.initialize_database()
    return db


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/audits")
def create_audit(req: AuditRequest) -> dict:
    try:
        report = run_website_audit(
            seed_url=req.url,
            max_depth=req.max_depth,
            max_pages=req.max_pages,
        )
        return report
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/audits")
def list_audits(limit: int = 30) -> list:
    return _get_db().list_audit_runs(limit=limit)


@app.get("/audits/{run_id}")
def get_audit(run_id: str) -> dict:
    report = _get_db().get_full_run_report(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="Audit run not found")
    model_path = PROJECT_ROOT / "models" / "extractability_lr_model.json"
    for page in report["pages"]:
        if page.get("is_available"):
            page["ml_prediction"] = predict_from_saved_model(page, model_path)
    return report


@app.get("/audits/{run_id}/export.csv")
def export_csv(run_id: str) -> Response:
    report = _get_db().get_full_run_report(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="Audit run not found")
    csv_body = export_run_to_csv(report)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.csv"'},
    )


@app.get("/audits/{run_id}/export.pdf")
def export_pdf(run_id: str) -> Response:
    report = _get_db().get_full_run_report(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="Audit run not found")
    pdf_bytes = export_run_to_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.pdf"'},
    )


@app.post("/observations")
def add_observation(req: CitationObservationRequest) -> dict:
    db = _get_db()
    obs = log_citation_observation(
        db=db,
        page_url=req.page_url,
        domain=req.domain,
        query_text=req.query_text,
        ai_platform=req.ai_platform,
        model_identifier=req.model_identifier,
        retrieved_in_search=req.retrieved_in_search,
        cited_in_answer=req.cited_in_answer,
        readiness_score_at_observation=req.readiness_score_at_observation,
        run_number=req.run_number,
        notes=req.notes,
    )
    return {"observation_id": obs.observation_id}
