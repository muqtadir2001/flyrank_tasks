"""Tests for Domain-Grouped ML Pipeline, Metrics, and End-to-End Local Server Audit."""

from __future__ import annotations

import http.server
import socketserver
import sys
import tempfile
import threading
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ml.metrics import compute_classification_metrics
from app.ml.models import MedianStandardScaler
from app.ml.pipeline import (
    STRUCTURAL_TECH_FEATURES,
    make_domain_grouped_folds,
    predict_from_saved_model,
    train_and_evaluate_suite,
)
from app.pipeline import run_website_audit


class _E2ESiteHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        if self.path == "/robots.txt":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"User-agent: *\nAllow: /\n")
        elif self.path == "/":
            html = (
                "<html><head><title>E2E Root Page</title>"
                '<meta name="description" content="End to end audit verification page with structured metadata." />'
                '<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage"}</script>'
                "</head><body><main><h1>Root Heading</h1>"
                "<p>This document measures readiness across structured metadata and citations in 2026.</p>"
                '<a href="/sub.html">Subpage</a></main></body></html>'
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(html)
        elif self.path == "/sub.html":
            html = (
                "<html><head><title>E2E Sub Page</title></head>"
                "<body><main><h1>Sub Heading</h1><p>Secondary content block.</p></main></body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(html)
        else:
            self.send_response(404)
            self.end_headers()


class TestMLAndEndToEnd(unittest.TestCase):
    def test_domain_grouped_folds_prevent_website_leakage(self) -> None:
        domains = ["a.com", "a.com", "b.com", "b.com", "c.org", "d.org"]
        y = [1, 1, 0, 0, 1, 0]
        folds = make_domain_grouped_folds(domains, y, n_splits=3)
        for train_idx, val_idx in folds:
            train_domains = {domains[i] for i in train_idx}
            val_domains = {domains[i] for i in val_idx}
            self.assertEqual(train_domains & val_domains, set())

    def test_scaler_and_ml_suite_train_and_predict(self) -> None:
        scaler = MedianStandardScaler()
        X_tr = [[1.0, None], [3.0, 10.0], [5.0, 20.0]]
        transformed = scaler.fit_transform(X_tr)
        self.assertEqual(len(transformed), 3)
        self.assertAlmostEqual(scaler.medians[1], 15.0)

        # Synthetic domain-separated linearly separable data to verify solver convergence
        rows = []
        for idx, dom in enumerate(["d1.com", "d2.com", "d3.com", "d4.com", "d5.com", "d6.com"]):
            for k in range(4):
                label = 1 if (idx % 2 == 0) else 0
                base = 10.0 if label == 1 else 1.0
                row = {f: base + k * 0.2 for f in STRUCTURAL_TECH_FEATURES}
                row["domain"] = dom
                row["overall_readiness_score"] = 85.0 if label == 1 else 35.0
                row["target"] = label
                rows.append(row)

        with tempfile.TemporaryDirectory() as tmpdir:
            model_path = Path(tmpdir) / "test_model.json"
            res = train_and_evaluate_suite(
                rows=rows,
                feature_names=STRUCTURAL_TECH_FEATURES,
                target_col="target",
                n_splits=3,
                save_model_path=model_path,
            )
            self.assertGreater(res["model_comparison"]["logistic_regression"]["roc_auc"], 0.85)
            self.assertTrue(model_path.exists())

            pred = predict_from_saved_model(
                {"title_length": 40, "json_ld_valid_count": 2, "heading_hierarchy_valid": True},
                model_path,
            )
            self.assertIsNotNone(pred)
            assert pred is not None
            self.assertIn("predicted_probability", pred)

    def test_metrics_computation(self) -> None:
        m = compute_classification_metrics([1, 1, 0, 0], [0.9, 0.7, 0.3, 0.1])
        self.assertEqual(m["accuracy"], 1.0)
        self.assertEqual(m["roc_auc"], 1.0)
        self.assertEqual(m["pr_auc"], 1.0)
        self.assertEqual(m["ndcg_at_10"], 1.0)

    def test_end_to_end_pipeline_persists_to_sqlite(self) -> None:
        httpd = socketserver.TCPServer(("127.0.0.1", 0), _E2ESiteHandler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "e2e.db"
                report = run_website_audit(
                    seed_url=f"http://127.0.0.1:{port}/",
                    max_depth=1,
                    max_pages=5,
                    request_delay=0.0,
                    db_path=db_path,
                )
                self.assertEqual(report["run"]["status"], "completed")
                self.assertEqual(report["run"]["pages_audited"], 2)
                self.assertIsNotNone(report["run"]["overall_readiness_score"])
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
