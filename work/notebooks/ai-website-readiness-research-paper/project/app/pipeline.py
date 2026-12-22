"""End-to-end Website Audit & Readiness Pipeline Orchestrator."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.audit.technical_auditor import TechnicalAuditor
from app.config import AppSettings, load_settings
from app.core.logging_config import configure_logging
from app.core.schemas import AuditRunRecord, CrawlStatus, utc_now_iso
from app.crawler.crawler import MultiPageCrawler, normalize_url
from app.database.db_manager import DatabaseManager
from app.extractors.content_analyzer import ContentExtractabilityAnalyzer
from app.recommendations.engine import RecommendationEngine
from app.scoring.readiness_scorer import ReadinessScorer, aggregate_website_score


logger = configure_logging(logger_name="ai_readiness.pipeline")


def run_website_audit(
    seed_url: str,
    max_depth: Optional[int] = None,
    max_pages: Optional[int] = None,
    request_delay: Optional[float] = None,
    settings: Optional[AppSettings] = None,
    db_path: Optional[Path] = None,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Execute full crawl -> audit -> extract -> score -> recommend -> persist pipeline."""
    cfg = settings or load_settings()
    crawler_cfg = replace(
        cfg.crawler,
        max_depth=max_depth if max_depth is not None else cfg.crawler.max_depth,
        max_pages=max_pages if max_pages is not None else cfg.crawler.max_pages,
        request_delay_seconds=(
            request_delay if request_delay is not None else cfg.crawler.request_delay_seconds
        ),
    )

    norm_seed = normalize_url(seed_url)
    if not norm_seed:
        raise ValueError(f"Invalid website URL: {seed_url}")
    domain = urllib.parse.urlsplit(norm_seed).netloc

    db = DatabaseManager(
        db_path=db_path or cfg.database.sqlite_path,
        enable_foreign_keys=cfg.database.enable_foreign_keys,
    )
    db.initialize_database()

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    run_record = AuditRunRecord(
        run_id=run_id,
        seed_url=norm_seed,
        domain=domain,
        max_depth=crawler_cfg.max_depth,
        max_pages=crawler_cfg.max_pages,
        status="running",
    )
    db.create_audit_run(run_record)

    if progress_callback:
        progress_callback({"event": "started", "run_id": run_id, "domain": domain})

    crawler = MultiPageCrawler(crawler_cfg)
    auditor = TechnicalAuditor(cfg.ai_crawler_agents)
    extractor = ContentExtractabilityAnalyzer()
    scorer = ReadinessScorer(cfg.scoring_weights)
    recommender = RecommendationEngine()

    def _crawl_cb(ev: Dict[str, Any]) -> None:
        if progress_callback:
            progress_callback({"event": "crawl_progress", "run_id": run_id, **ev})

    artifacts, site_meta = crawler.crawl(norm_seed, progress_callback=_crawl_cb)

    page_reports = []
    pages_audited = 0
    pages_failed = 0
    pages_filtered = 0

    for art in artifacts:
        rec = art.record
        if rec.status == CrawlStatus.SUCCESS:
            pages_audited += 1
        elif rec.status.is_failed:
            pages_failed += 1
        elif rec.status.is_filtered:
            pages_filtered += 1

        tech = auditor.audit_page(rec, art.html, art.headers, site_meta)
        content = extractor.analyze(rec.url, rec.domain, art.html, tech)
        score = scorer.score_page(rec, tech, content)
        recs = recommender.generate(rec, tech, content, score)

        page_reports.append(score)
        db.save_page_audit_bundle(
            run_id=run_id,
            crawl=rec,
            tech=tech,
            content=content,
            score=score,
            recommendations=recs,
        )

    site_score, site_confidence = aggregate_website_score(page_reports)
    db.update_audit_run_summary(
        run_id=run_id,
        status="completed",
        pages_discovered=int(site_meta["pages_discovered"]),
        pages_audited=pages_audited,
        pages_failed=pages_failed,
        pages_filtered=pages_filtered,
        overall_readiness_score=site_score,
        confidence_index=site_confidence,
        completed_at=utc_now_iso(),
    )

    if progress_callback:
        progress_callback(
            {
                "event": "completed",
                "run_id": run_id,
                "overall_readiness_score": site_score,
                "pages_audited": pages_audited,
            }
        )

    full_report = db.get_full_run_report(run_id)
    assert full_report is not None
    return full_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run end-to-end AI readiness audit.")
    parser.add_argument("--url", required=True, help="Seed website URL to audit")
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--delay", type=float, default=0.25)
    parser.add_argument("--json-events", action="store_true", help="Stream NDJSON progress events")
    args = parser.parse_args()

    def _emit(ev: Dict[str, Any]) -> None:
        if args.json_events:
            print(json.dumps(ev), flush=True)

    report = run_website_audit(
        seed_url=args.url,
        max_depth=args.max_depth,
        max_pages=args.max_pages,
        request_delay=args.delay,
        progress_callback=_emit if args.json_events else None,
    )
    if args.json_events:
        print(json.dumps({"event": "result", "run_id": report["run"]["run_id"]}), flush=True)
    else:
        print(json.dumps(report["run"], indent=2))


if __name__ == "__main__":
    main()
