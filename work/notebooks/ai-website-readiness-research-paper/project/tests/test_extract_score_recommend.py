"""Tests for Content Extractability, Readiness Scoring, Recommendations, and Exporters."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.audit.technical_auditor import TechnicalAuditor
from app.config import load_settings
from app.core.schemas import CrawlStatus, DiscoverySource, PageCrawlRecord
from app.crawler.crawler import RobotsRulesEngine
from app.extractors.content_analyzer import ContentExtractabilityAnalyzer, compute_flesch_reading_ease
from app.recommendations.engine import RecommendationEngine
from app.reports.exporter import export_run_to_csv, export_run_to_pdf
from app.scoring.readiness_scorer import ReadinessScorer, aggregate_website_score


SAMPLE_RICH_HTML = """<!doctype html>
<html>
<head>
  <title>Evidence-Based AI Readiness Evaluation Guide</title>
  <meta name="description" content="Complete technical guide explaining how AI search pipelines crawl, extract, and validate structured web documents." />
  <meta name="author" content="Dr. Jane Doe" />
  <link rel="canonical" href="https://example.org/guide" />
  <script type="application/ld+json">
  {"@context": "https://schema.org", "@type": "TechArticle", "headline": "AI Readiness Guide"}
  </script>
</head>
<body>
  <nav><a href="/">Home</a><a href="/about">About</a></nav>
  <main>
    <h1>Evidence-Based AI Readiness Evaluation</h1>
    <p>Generative search readiness refers to how reliably automated retrieval systems discover, parse, and verify web documents. In 2026, benchmark audits across 10 domains measured a 100% crawl success rate for valid sitemaps.</p>
    <h2>Structured Data and Citations</h2>
    <p>According to <a href="https://schema.org/">Schema.org</a> and <a href="https://www.w3.org/">W3C</a> specifications, JSON-LD annotations reduce entity ambiguity by 42% in automated extraction tests.</p>
    <ul>
      <li>Ensure a single H1 heading and sequential H2 subheadings.</li>
      <li>Include explicit author and publication date metadata.</li>
      <li>Validate JSON-LD blocks before publishing updates.</li>
    </ul>
  </main>
</body>
</html>
"""


class TestExtractScoreRecommend(unittest.TestCase):
    def test_flesch_readability_requires_minimum_length(self) -> None:
        self.assertIsNone(compute_flesch_reading_ease("Too short."))
        score = compute_flesch_reading_ease(" ".join(["Simple clear technical prose works well."] * 10))
        self.assertIsNotNone(score)
        assert score is not None
        self.assertGreater(score, 20.0)

    def test_scoring_and_recommendations_with_failed_page_handling(self) -> None:
        settings = load_settings()
        auditor = TechnicalAuditor(settings.ai_crawler_agents)
        analyzer = ContentExtractabilityAnalyzer()
        scorer = ReadinessScorer(settings.scoring_weights)
        recommender = RecommendationEngine()

        site_meta = {
            "robots_available": True,
            "robots_engine": RobotsRulesEngine("User-agent: *\nAllow: /\n"),
            "sitemap_available": True,
            "llms_txt_available": False,
        }

        good_crawl = PageCrawlRecord(
            url="https://example.org/guide",
            normalized_url="https://example.org/guide",
            domain="example.org",
            depth=0,
            discovery_source=DiscoverySource.SEED,
            status=CrawlStatus.SUCCESS,
            http_status_code=200,
            is_indexable=True,
            response_time_ms=140.0,
        )
        tech = auditor.audit_page(good_crawl, SAMPLE_RICH_HTML, {}, site_meta)
        content = analyzer.analyze(good_crawl.url, good_crawl.domain, SAMPLE_RICH_HTML, tech)
        score = scorer.score_page(good_crawl, tech, content)
        recs = recommender.generate(good_crawl, tech, content, score)

        self.assertTrue(content.extraction_succeeded)
        self.assertTrue(content.source_attribution_present)
        self.assertGreaterEqual(content.external_citation_count, 2)
        self.assertIsNotNone(score.overall_score)
        assert score.overall_score is not None
        self.assertGreater(score.overall_score, 75.0)
        self.assertTrue(any("llms.txt" in r.problem_description for r in recs))

        failed_crawl = PageCrawlRecord(
            url="https://example.org/broken",
            normalized_url="https://example.org/broken",
            domain="example.org",
            depth=1,
            discovery_source=DiscoverySource.INTERNAL_LINK,
            status=CrawlStatus.FAILED_HTTP,
            http_status_code=503,
            failure_reason="HTTP 503: Service Unavailable",
        )
        failed_tech = auditor.audit_page(failed_crawl, None, {}, site_meta)
        failed_content = analyzer.analyze(failed_crawl.url, failed_crawl.domain, None, failed_tech)
        failed_score = scorer.score_page(failed_crawl, failed_tech, failed_content)
        self.assertFalse(failed_score.is_available)
        self.assertIsNone(failed_score.overall_score)

        site_score, _ = aggregate_website_score([score, failed_score])
        self.assertEqual(site_score, score.overall_score)

    def test_csv_and_pdf_exporters_produce_valid_outputs(self) -> None:
        sample_report = {
            "run": {
                "run_id": "run-test-export",
                "seed_url": "https://example.org",
                "domain": "example.org",
                "created_at": "2026-12-07T00:00:00Z",
                "completed_at": "2026-12-07T00:00:05Z",
                "pages_discovered": 1,
                "pages_audited": 1,
                "pages_failed": 0,
                "pages_filtered": 0,
                "overall_readiness_score": 82.5,
            },
            "pages": [
                {
                    "url": "https://example.org/",
                    "depth": 0,
                    "discovery_source": "seed",
                    "status": "success",
                    "http_status_code": 200,
                    "is_indexable": 1,
                    "response_time_ms": 120.0,
                    "title": "Example Home",
                    "meta_description_length": 90,
                    "json_ld_valid_count": 1,
                    "schema_types": ["WebSite"],
                    "extracted_word_count": 250,
                    "main_to_boilerplate_ratio": 0.65,
                    "readability_flesch_ease": 58.0,
                    "external_citation_count": 2,
                    "is_available": 1,
                    "unavailable_reason": None,
                    "overall_score": 82.5,
                    "confidence_index": 1.0,
                    "technical_accessibility_score": 23.0,
                    "structured_data_quality_score": 16.0,
                    "content_extractability_score": 21.5,
                    "information_citation_quality_score": 12.0,
                    "ai_crawler_policy_score": 10.0,
                    "recommendations": [],
                }
            ],
        }
        csv_text = export_run_to_csv(sample_report)
        self.assertIn("run-test-export", csv_text)
        self.assertIn("82.5", csv_text)

        pdf_bytes = export_run_to_pdf(sample_report)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf_bytes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
