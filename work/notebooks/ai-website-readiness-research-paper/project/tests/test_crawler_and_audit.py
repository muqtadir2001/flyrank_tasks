"""Tests for Multi-Page Crawler and Technical Auditor against a live local HTTP server."""

from __future__ import annotations

import http.server
import socketserver
import sys
import threading
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.audit.technical_auditor import TechnicalAuditor
from app.config import CrawlerConfig, load_settings
from app.core.schemas import CrawlStatus, PolicyDirective
from app.crawler.crawler import MultiPageCrawler, RobotsRulesEngine


class _MockSiteHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        if self.path == "/robots.txt":
            body = (
                "User-agent: GPTBot\nDisallow: /\n\n"
                "User-agent: OAI-SearchBot\nAllow: /\n\n"
                "User-agent: *\nDisallow: /private/\nAllow: /\n"
                f"Sitemap: http://127.0.0.1:{self.server.server_address[1]}/sitemap.xml\n"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/sitemap.xml":
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                f"<url><loc>{base}/guide.html</loc></url>"
                f"<url><loc>{base}/private/secret.html</loc></url>"
                "</urlset>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/llms.txt":
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown")
            self.end_headers()
            self.wfile.write(b"# Test Site\n> Docs\n")
        elif self.path == "/":
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            html = f"""<!doctype html><html><head>
            <title>Test Home Page for AI Readiness</title>
            <meta name="description" content="A well structured test home page describing AI readiness metrics and citation pipelines." />
            <link rel="canonical" href="{base}/" />
            <script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebSite","name":"Test"}}</script>
            <script type="application/ld+json">{{bad json</script>
            </head><body>
            <main>
              <h1>AI Search Readiness Overview</h1>
              <p>AI search readiness measures how cleanly structured content is discovered and parsed in 2026.</p>
              <h2>Technical Factors</h2>
              <p>Schema markup provides explicit entity context according to Schema.org standards.</p>
              <a href="/redirect-me">Redirected Page</a>
              <a href="/missing.html">Broken Link</a>
              <a href="/asset.json">JSON Asset</a>
              <a href="https://schema.org/WebSite">External Reference</a>
              <img src="a.png" alt="Diagram" /><img src="b.png" />
            </main></body></html>""".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)
        elif self.path == "/guide.html":
            html = """<!doctype html><html><head>
            <title>Technical Guide</title>
            <meta name="robots" content="noindex" />
            </head><body><h1>Guide</h1><p>Short guide text.</p></body></html>""".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(html)
        elif self.path == "/redirect-me":
            self.send_response(301)
            self.send_header("Location", "/guide.html")
            self.end_headers()
        elif self.path == "/asset.json":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"hello": "world"}')
        else:
            self.send_response(404)
            self.end_headers()


class TestCrawlerAndAuditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = socketserver.TCPServer(("127.0.0.1", 0), _MockSiteHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_robots_engine_evaluates_ai_agents(self) -> None:
        engine = RobotsRulesEngine(
            "User-agent: GPTBot\nDisallow: /\n\nUser-agent: OAI-SearchBot\nAllow: /\n"
        )
        d_gpt, _ = engine.evaluate("GPTBot", "/docs")
        d_oai, _ = engine.evaluate("OAI-SearchBot", "/docs")
        d_claude, _ = engine.evaluate("ClaudeBot", "/docs")
        self.assertEqual(d_gpt, "disallowed")
        self.assertEqual(d_oai, "allowed")
        self.assertEqual(d_claude, "unspecified")

    def test_crawler_distinguishes_success_filtered_and_failed(self) -> None:
        cfg = CrawlerConfig(
            max_depth=2,
            max_pages=15,
            request_delay_seconds=0.0,
            timeout_seconds=5,
            max_retries=0,
            respect_robots_txt=True,
            user_agent="TestBot/1.0",
        )
        crawler = MultiPageCrawler(cfg)
        base = f"http://127.0.0.1:{self.port}"
        artifacts, meta = crawler.crawl(f"{base}/")

        by_url = {a.record.url: a for a in artifacts}
        self.assertEqual(by_url[f"{base}/"].record.status, CrawlStatus.SUCCESS)
        self.assertEqual(by_url[f"{base}/private/secret.html"].record.status, CrawlStatus.FILTERED_ROBOTS)
        self.assertEqual(by_url[f"{base}/asset.json"].record.status, CrawlStatus.FILTERED_NON_HTML)
        self.assertEqual(by_url[f"{base}/missing.html"].record.status, CrawlStatus.FAILED_HTTP)
        self.assertEqual(by_url[f"{base}/redirect-me"].record.redirect_chain, [f"{base}/redirect-me"])
        self.assertFalse(by_url[f"{base}/guide.html"].record.is_indexable)
        self.assertTrue(meta["llms_txt_available"])
        self.assertTrue(meta["sitemap_available"])

        # Audit home page
        settings = load_settings()
        auditor = TechnicalAuditor(settings.ai_crawler_agents)
        home_art = by_url[f"{base}/"]
        audit = auditor.audit_page(home_art.record, home_art.html, home_art.headers, meta)
        self.assertEqual(audit.json_ld_blocks_found, 2)
        self.assertEqual(audit.json_ld_valid_count, 1)
        self.assertEqual(audit.schema_types, ["WebSite"])
        self.assertEqual(audit.image_count, 2)
        self.assertEqual(audit.images_with_alt_count, 1)
        pol_map = {p.user_agent: p.robots_directive for p in audit.ai_crawler_policies}
        self.assertEqual(pol_map["GPTBot"], PolicyDirective.DISALLOWED)
        self.assertEqual(pol_map["OAI-SearchBot"], PolicyDirective.ALLOWED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
