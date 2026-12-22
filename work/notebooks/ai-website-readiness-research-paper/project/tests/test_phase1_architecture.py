"""Phase 1 unit & integration tests for configuration, schemas, and SQLite persistence."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import ConfigurationError, load_settings
from app.core.schemas import (
    AuditRunRecord,
    CrawlStatus,
    DiscoverySource,
    PageCrawlRecord,
    ReadinessScoreReport,
)
from app.database.db_manager import DatabaseManager


class TestPhase1Configuration(unittest.TestCase):
    def test_default_settings_load_and_weights_sum_to_100(self) -> None:
        settings = load_settings()
        self.assertAlmostEqual(settings.scoring_weights.total, 100.0, places=6)
        self.assertEqual(
            set(settings.ai_crawler_agents),
            {
                "GPTBot",
                "OAI-SearchBot",
                "ChatGPT-User",
                "ClaudeBot",
                "PerplexityBot",
                "Google-Extended",
            },
        )
        self.assertTrue(settings.crawler.respect_robots_txt)

    def test_invalid_weights_raise_configuration_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_cfg_path = Path(tmpdir) / "bad_settings.json"
            raw = json.loads((PROJECT_ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
            raw["scoring_weights"]["technical_accessibility"] = 10.0  # total becomes 85.0
            bad_cfg_path.write_text(json.dumps(raw), encoding="utf-8")

            with self.assertRaises(ConfigurationError):
                load_settings(bad_cfg_path)


class TestPhase1Schemas(unittest.TestCase):
    def test_crawl_status_distinguishes_failed_and_filtered(self) -> None:
        self.assertTrue(CrawlStatus.FAILED_HTTP.is_failed)
        self.assertFalse(CrawlStatus.FAILED_HTTP.is_filtered)
        self.assertTrue(CrawlStatus.FILTERED_ROBOTS.is_filtered)
        self.assertFalse(CrawlStatus.FILTERED_ROBOTS.is_failed)
        self.assertFalse(CrawlStatus.SUCCESS.is_failed)
        self.assertFalse(CrawlStatus.SUCCESS.is_filtered)

    def test_unavailable_readiness_report_never_assigns_silent_zero(self) -> None:
        report = ReadinessScoreReport(
            target_url="https://example.com/private",
            is_available=False,
            unavailable_reason="HTTP 403 Forbidden",
            overall_score=None,
            confidence_index=0.0,
        )
        self.assertFalse(report.is_available)
        self.assertIsNone(report.overall_score)
        self.assertIn("403", report.unavailable_reason or "")

    def test_page_crawl_record_defaults(self) -> None:
        record = PageCrawlRecord(
            url="https://example.com/",
            normalized_url="https://example.com/",
            domain="example.com",
            depth=0,
            discovery_source=DiscoverySource.SEED,
            status=CrawlStatus.SUCCESS,
            http_status_code=200,
        )
        self.assertEqual(record.redirect_chain, [])
        self.assertTrue(len(record.crawled_at) > 0)


class TestPhase1Database(unittest.TestCase):
    def test_database_initialization_and_audit_run_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_readiness.db"
            manager = DatabaseManager(db_path=db_path, enable_foreign_keys=True)
            manager.initialize_database()

            tables = set(manager.list_tables())
            expected_tables = {
                "audit_runs",
                "crawl_records",
                "technical_audits",
                "crawler_policies",
                "content_analyses",
                "readiness_scores",
                "recommendations",
                "ml_citation_observations",
            }
            self.assertEqual(tables, expected_tables)

            run = AuditRunRecord(
                run_id="run-phase1-test-001",
                seed_url="https://example.com",
                domain="example.com",
                max_depth=2,
                max_pages=25,
                status="initialized",
            )
            manager.create_audit_run(run)
            fetched = manager.get_audit_run("run-phase1-test-001")
            self.assertIsNotNone(fetched)
            assert fetched is not None
            self.assertEqual(fetched.seed_url, "https://example.com")
            self.assertEqual(fetched.max_pages, 25)
            self.assertIsNone(fetched.overall_readiness_score)


if __name__ == "__main__":
    unittest.main(verbosity=2)
