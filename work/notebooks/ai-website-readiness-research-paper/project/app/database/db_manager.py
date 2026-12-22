"""SQLite database connection and full multi-table persistence manager."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from app.core.schemas import (
    AuditRunRecord,
    ContentExtractabilityRecord,
    MLObservationRecord,
    PageCrawlRecord,
    ReadinessScoreReport,
    RecommendationItem,
    TechnicalAuditRecord,
)


SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


class DatabaseManager:
    """Manages SQLite schema lifecycle and full audit/ML persistence."""

    def __init__(self, db_path: Path, enable_foreign_keys: bool = True) -> None:
        self.db_path = Path(db_path)
        self.enable_foreign_keys = enable_foreign_keys

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            if self.enable_foreign_keys:
                conn.execute("PRAGMA foreign_keys = ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_database(self) -> None:
        if not SCHEMA_PATH.exists():
            raise FileNotFoundError(f"Schema SQL file not found: {SCHEMA_PATH}")
        ddl = SCHEMA_PATH.read_text(encoding="utf-8")
        with self.connect() as conn:
            conn.executescript(ddl)

    def list_tables(self) -> List[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            ).fetchall()
            return [str(r["name"]) for r in rows]

    def create_audit_run(self, run: AuditRunRecord) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_runs (
                    run_id, seed_url, domain, max_depth, max_pages, status,
                    pages_discovered, pages_audited, pages_failed, pages_filtered,
                    overall_readiness_score, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    run.run_id,
                    run.seed_url,
                    run.domain,
                    run.max_depth,
                    run.max_pages,
                    run.status,
                    run.pages_discovered,
                    run.pages_audited,
                    run.pages_failed,
                    run.pages_filtered,
                    run.overall_readiness_score,
                    run.created_at,
                    run.completed_at,
                ),
            )

    def update_audit_run_summary(
        self,
        run_id: str,
        status: str,
        pages_discovered: int,
        pages_audited: int,
        pages_failed: int,
        pages_filtered: int,
        overall_readiness_score: Optional[float],
        confidence_index: float,
        completed_at: str,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE audit_runs
                SET status = ?, pages_discovered = ?, pages_audited = ?,
                    pages_failed = ?, pages_filtered = ?,
                    overall_readiness_score = ?, confidence_index = ?, completed_at = ?
                WHERE run_id = ?;
                """,
                (
                    status,
                    pages_discovered,
                    pages_audited,
                    pages_failed,
                    pages_filtered,
                    overall_readiness_score,
                    confidence_index,
                    completed_at,
                    run_id,
                ),
            )

    def save_page_audit_bundle(
        self,
        run_id: str,
        crawl: PageCrawlRecord,
        tech: TechnicalAuditRecord,
        content: ContentExtractabilityRecord,
        score: ReadinessScoreReport,
        recommendations: List[RecommendationItem],
    ) -> int:
        """Persist one page's complete audit bundle atomically and return crawl_record_id."""
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT OR REPLACE INTO crawl_records (
                    run_id, url, normalized_url, domain, depth, discovery_source,
                    status, http_status_code, final_url, redirect_chain_json,
                    content_type, is_indexable, failure_reason, response_time_ms, crawled_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    run_id,
                    crawl.url,
                    crawl.normalized_url,
                    crawl.domain,
                    crawl.depth,
                    crawl.discovery_source.value,
                    crawl.status.value,
                    crawl.http_status_code,
                    crawl.final_url,
                    json.dumps(crawl.redirect_chain),
                    crawl.content_type,
                    None if crawl.is_indexable is None else int(crawl.is_indexable),
                    crawl.failure_reason,
                    crawl.response_time_ms,
                    crawl.crawled_at,
                ),
            )
            crawl_record_id = int(cur.lastrowid)

            conn.execute(
                """
                INSERT INTO technical_audits (
                    crawl_record_id, title, title_length, meta_description,
                    meta_description_length, canonical_url, robots_meta_json,
                    heading_counts_json, heading_hierarchy_valid, internal_link_count,
                    image_count, images_with_alt_count, json_ld_blocks_found,
                    json_ld_valid_count, schema_types_json, sitemap_available,
                    robots_txt_available, llms_txt_available
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    crawl_record_id,
                    tech.title,
                    tech.title_length,
                    tech.meta_description,
                    tech.meta_description_length,
                    tech.canonical_url,
                    json.dumps(tech.robots_meta_directives),
                    json.dumps(tech.heading_counts),
                    int(tech.heading_hierarchy_valid),
                    tech.internal_link_count,
                    tech.image_count,
                    tech.images_with_alt_count,
                    tech.json_ld_blocks_found,
                    tech.json_ld_valid_count,
                    json.dumps(tech.schema_types),
                    int(tech.sitemap_available),
                    int(tech.robots_txt_available),
                    int(tech.llms_txt_available),
                ),
            )

            for pol in tech.ai_crawler_policies:
                conn.execute(
                    """
                    INSERT INTO crawler_policies (
                        crawl_record_id, user_agent, robots_directive, matched_rule
                    ) VALUES (?, ?, ?, ?);
                    """,
                    (
                        crawl_record_id,
                        pol.user_agent,
                        pol.robots_directive.value,
                        pol.matched_rule,
                    ),
                )

            conn.execute(
                """
                INSERT INTO content_analyses (
                    crawl_record_id, extraction_succeeded, extracted_word_count,
                    main_to_boilerplate_ratio, readability_flesch_ease,
                    heading_organization_score, answer_completeness_score,
                    information_clarity_score, entity_count, factual_claim_count,
                    external_citation_count, source_attribution_present,
                    semantic_coherence_score, failure_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    crawl_record_id,
                    int(content.extraction_succeeded),
                    content.extracted_word_count,
                    content.main_to_boilerplate_ratio,
                    content.readability_flesch_ease,
                    content.heading_organization_score,
                    content.answer_completeness_score,
                    content.information_clarity_score,
                    content.entity_count,
                    content.factual_claim_count,
                    content.external_citation_count,
                    int(content.source_attribution_present),
                    content.semantic_coherence_score,
                    content.failure_reason,
                ),
            )

            cats = score.category_scores
            all_deductions = []
            for cat in cats.values():
                for d in cat.deductions:
                    all_deductions.append(
                        {
                            "category": cat.category,
                            "metric_name": d.metric_name,
                            "points_deducted": d.points_deducted,
                            "max_points": d.max_points,
                            "evidence": d.evidence,
                        }
                    )

            conn.execute(
                """
                INSERT INTO readiness_scores (
                    crawl_record_id, is_available, unavailable_reason, overall_score,
                    confidence_index, technical_accessibility_score,
                    structured_data_quality_score, content_extractability_score,
                    information_citation_quality_score, ai_crawler_policy_score,
                    deductions_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    crawl_record_id,
                    int(score.is_available),
                    score.unavailable_reason,
                    score.overall_score,
                    score.confidence_index,
                    cats["technical_accessibility"].raw_score if "technical_accessibility" in cats else None,
                    cats["structured_data_quality"].raw_score if "structured_data_quality" in cats else None,
                    cats["content_extractability"].raw_score if "content_extractability" in cats else None,
                    cats["information_citation_quality"].raw_score if "information_citation_quality" in cats else None,
                    cats["ai_crawler_policy"].raw_score if "ai_crawler_policy" in cats else None,
                    json.dumps(all_deductions),
                ),
            )

            for rec in recommendations:
                conn.execute(
                    """
                    INSERT INTO recommendations (
                        crawl_record_id, category, severity, problem_description,
                        evidence, explanation, recommended_solution,
                        expected_improvement, suggested_snippet
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        crawl_record_id,
                        rec.category,
                        rec.severity.value,
                        rec.problem_description,
                        rec.evidence,
                        rec.explanation,
                        rec.recommended_solution,
                        rec.expected_improvement,
                        rec.suggested_snippet,
                    ),
                )

            return crawl_record_id

    def get_audit_run(self, run_id: str) -> Optional[AuditRunRecord]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM audit_runs WHERE run_id = ?;", (run_id,)
            ).fetchone()
            if row is None:
                return None
            return AuditRunRecord(
                run_id=str(row["run_id"]),
                seed_url=str(row["seed_url"]),
                domain=str(row["domain"]),
                max_depth=int(row["max_depth"]),
                max_pages=int(row["max_pages"]),
                status=str(row["status"]),
                pages_discovered=int(row["pages_discovered"]),
                pages_audited=int(row["pages_audited"]),
                pages_failed=int(row["pages_failed"]),
                pages_filtered=int(row["pages_filtered"]),
                overall_readiness_score=row["overall_readiness_score"],
                created_at=str(row["created_at"]),
                completed_at=row["completed_at"],
            )

    def list_audit_runs(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_runs ORDER BY created_at DESC LIMIT ?;", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_full_run_report(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve complete structured audit report for dashboard & exporters."""
        with self.connect() as conn:
            run_row = conn.execute(
                "SELECT * FROM audit_runs WHERE run_id = ?;", (run_id,)
            ).fetchone()
            if run_row is None:
                return None

            page_rows = conn.execute(
                """
                SELECT
                    c.*,
                    t.title, t.title_length, t.meta_description, t.meta_description_length,
                    t.canonical_url, t.robots_meta_json, t.heading_counts_json,
                    t.heading_hierarchy_valid, t.internal_link_count, t.image_count,
                    t.images_with_alt_count, t.json_ld_blocks_found, t.json_ld_valid_count,
                    t.schema_types_json, t.sitemap_available, t.robots_txt_available, t.llms_txt_available,
                    ca.extraction_succeeded, ca.extracted_word_count, ca.main_to_boilerplate_ratio,
                    ca.readability_flesch_ease, ca.heading_organization_score,
                    ca.answer_completeness_score, ca.information_clarity_score,
                    ca.entity_count, ca.factual_claim_count, ca.external_citation_count,
                    ca.source_attribution_present, ca.semantic_coherence_score,
                    rs.is_available, rs.unavailable_reason, rs.overall_score, rs.confidence_index,
                    rs.technical_accessibility_score, rs.structured_data_quality_score,
                    rs.content_extractability_score, rs.information_citation_quality_score,
                    rs.ai_crawler_policy_score, rs.deductions_json
                FROM crawl_records c
                LEFT JOIN technical_audits t ON t.crawl_record_id = c.id
                LEFT JOIN content_analyses ca ON ca.crawl_record_id = c.id
                LEFT JOIN readiness_scores rs ON rs.crawl_record_id = c.id
                WHERE c.run_id = ?
                ORDER BY c.depth ASC, c.id ASC;
                """,
                (run_id,),
            ).fetchall()

            pages: List[Dict[str, Any]] = []
            for pr in page_rows:
                cid = pr["id"]
                pols = conn.execute(
                    "SELECT user_agent, robots_directive, matched_rule FROM crawler_policies WHERE crawl_record_id = ?;",
                    (cid,),
                ).fetchall()
                recs = conn.execute(
                    "SELECT category, severity, problem_description, evidence, explanation, recommended_solution, expected_improvement, suggested_snippet FROM recommendations WHERE crawl_record_id = ?;",
                    (cid,),
                ).fetchall()

                p_dict = dict(pr)
                p_dict["redirect_chain"] = json.loads(p_dict.pop("redirect_chain_json", "[]") or "[]")
                p_dict["robots_meta_directives"] = json.loads(p_dict.pop("robots_meta_json", "[]") or "[]")
                p_dict["heading_counts"] = json.loads(p_dict.pop("heading_counts_json", "{}") or "{}")
                p_dict["schema_types"] = json.loads(p_dict.pop("schema_types_json", "[]") or "[]")
                p_dict["deductions"] = json.loads(p_dict.pop("deductions_json", "[]") or "[]")
                p_dict["ai_crawler_policies"] = [dict(x) for x in pols]
                p_dict["recommendations"] = [dict(x) for x in recs]
                pages.append(p_dict)

            return {"run": dict(run_row), "pages": pages}

    def add_citation_observation(self, obs: MLObservationRecord) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ml_citation_observations (
                    observation_id, domain, page_url, query_text, ai_platform,
                    model_identifier, observed_at, retrieved_in_search, cited_in_answer,
                    readiness_score_at_observation, run_number, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    obs.observation_id,
                    obs.domain,
                    obs.page_url,
                    obs.query_text,
                    obs.ai_platform,
                    obs.model_identifier,
                    obs.observed_at,
                    obs.retrieved_in_search,
                    obs.cited_in_answer,
                    obs.readiness_score_at_observation,
                    obs.run_number,
                    obs.notes,
                ),
            )

    def list_citation_observations(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ml_citation_observations ORDER BY observed_at DESC LIMIT ?;",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
