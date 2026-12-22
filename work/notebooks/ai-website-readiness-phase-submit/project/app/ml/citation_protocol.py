"""Controlled AI Search Citation Observation Protocol & Dataset Manager."""

from __future__ import annotations

import csv
import uuid
from pathlib import Path
from typing import Any, Dict, List

from app.core.schemas import MLObservationRecord, utc_now_iso
from app.database.db_manager import DatabaseManager


def log_citation_observation(
    db: DatabaseManager,
    page_url: str,
    domain: str,
    query_text: str,
    ai_platform: str,
    model_identifier: str,
    retrieved_in_search: int,
    cited_in_answer: int,
    readiness_score_at_observation: float | None = None,
    run_number: int = 1,
    notes: str | None = None,
) -> MLObservationRecord:
    """Persist a verified controlled AI search observation to SQLite."""
    obs = MLObservationRecord(
        observation_id=f"obs-{uuid.uuid4().hex[:12]}",
        domain=domain.lower().strip(),
        page_url=page_url.strip(),
        query_text=query_text.strip(),
        ai_platform=ai_platform.strip(),
        model_identifier=model_identifier.strip(),
        observed_at=utc_now_iso(),
        retrieved_in_search=1 if retrieved_in_search else 0,
        cited_in_answer=1 if cited_in_answer else 0,
        readiness_score_at_observation=readiness_score_at_observation,
        run_number=run_number,
        notes=notes,
    )
    db.add_citation_observation(obs)
    return obs


def export_observations_csv(observations: List[Dict[str, Any]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "observation_id",
        "domain",
        "page_url",
        "query_text",
        "ai_platform",
        "model_identifier",
        "observed_at",
        "retrieved_in_search",
        "cited_in_answer",
        "readiness_score_at_observation",
        "run_number",
        "notes",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in observations:
            writer.writerow({k: row.get(k) for k in fieldnames})
