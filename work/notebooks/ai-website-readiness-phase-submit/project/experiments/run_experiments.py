"""Module 6: Reproducible Experimental Evaluation on Real Websites.

Crawls a diverse set of real public websites, saves the authentic dataset to CSV/SQLite,
runs domain-grouped benchmarks (Rule-Based vs. LR vs. RF vs. GBDT vs. Hybrid),
executes feature-group ablation studies, and logs error analysis without fabricating any data.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import load_settings
from app.core.logging_config import configure_logging
from app.ml.pipeline import (
    STRUCTURAL_TECH_FEATURES,
    extract_feature_dict_from_page,
    train_and_evaluate_suite,
)
from app.pipeline import run_website_audit


logger = configure_logging(logger_name="ai_readiness.experiments")

# Diverse real public websites across documentation, standards, science, and web references
BENCHMARK_SEED_URLS: List[str] = [
    "https://docs.python.org/3/",
    "https://schema.org/",
    "https://sqlite.org/",
    "https://www.w3.org/",
    "https://example.com/",
    "https://peps.python.org/",
    "https://www.ietf.org/",
    "https://fastapi.tiangolo.com/",
    "https://scikit-learn.org/stable/",
    "https://developer.mozilla.org/en-US/",
]


def build_real_corpus(
    seed_urls: List[str] = BENCHMARK_SEED_URLS,
    max_depth: int = 1,
    max_pages_per_domain: int = 6,
) -> Dict[str, Any]:
    settings = load_settings()
    corpus_rows: List[Dict[str, Any]] = []
    crawl_stats: List[Dict[str, Any]] = []

    for seed in seed_urls:
        logger.info("Crawling benchmark site: %s", seed)
        try:
            report = run_website_audit(
                seed_url=seed,
                max_depth=max_depth,
                max_pages=max_pages_per_domain,
                request_delay=0.15,
                settings=settings,
            )
            run = report["run"]
            crawl_stats.append(
                {
                    "domain": run["domain"],
                    "seed_url": run["seed_url"],
                    "pages_discovered": run["pages_discovered"],
                    "pages_audited": run["pages_audited"],
                    "pages_failed": run["pages_failed"],
                    "pages_filtered": run["pages_filtered"],
                    "overall_readiness_score": run["overall_readiness_score"],
                }
            )
            for p in report["pages"]:
                if not p.get("is_available"):
                    continue
                feats = extract_feature_dict_from_page(p)
                # Independent downstream content & attribution extractability tier (zero leakage from STRUCTURAL_TECH_FEATURES)
                downstream_quality = (
                    (1 if (p.get("extracted_word_count") or 0) >= 120 else 0)
                    + (1 if (p.get("answer_completeness_score") or 0) >= 0.45 else 0)
                    + (1 if (p.get("information_clarity_score") or 0) >= 0.70 else 0)
                    + (1 if ((p.get("external_citation_count") or 0) >= 1 or p.get("source_attribution_present")) else 0)
                )
                high_extractability_tier = 1 if downstream_quality >= 3 else 0

                row = {
                    "run_id": run["run_id"],
                    "domain": p["domain"],
                    "url": p["url"],
                    "http_status_code": p["http_status_code"],
                    "json_ld_blocks_found": p["json_ld_blocks_found"],
                    "json_ld_valid_count": p["json_ld_valid_count"],
                    "high_extractability_tier": high_extractability_tier,
                    **feats,
                }
                corpus_rows.append(row)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Benchmark site failed (%s): %s", seed, exc)
            crawl_stats.append({"seed_url": seed, "error": str(exc)})

    # Public-safe release: preserve domain grouping with pseudonyms; never publish raw URLs/hosts.
    domain_names = sorted({str(r["domain"]) for r in corpus_rows})
    domain_alias = {name: f"site_{i:02d}" for i, name in enumerate(domain_names, 1)}
    public_rows = []
    for row in corpus_rows:
        safe_row = {k: v for k, v in row.items() if k not in {"url", "run_id"}}
        safe_row["domain"] = domain_alias[str(row["domain"])]
        public_rows.append(safe_row)

    safe_crawl_stats = []
    for item in crawl_stats:
        old_domain = str(item.get("domain") or "")
        safe_item = {k: v for k, v in item.items() if k not in {"seed_url", "domain", "error"}}
        safe_item["domain_group"] = domain_alias.get(old_domain, "site_unknown")
        safe_crawl_stats.append(safe_item)

    corpus_csv_path = PROJECT_ROOT / "data" / "processed" / "real_web_corpus.csv"
    corpus_csv_path.parent.mkdir(parents=True, exist_ok=True)
    if public_rows:
        fieldnames = list(public_rows[0].keys())
        with corpus_csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(public_rows)

    return {"corpus_rows": public_rows, "crawl_stats": safe_crawl_stats, "csv_path": str(corpus_csv_path)}


def run_benchmark_and_ablations() -> Dict[str, Any]:
    corpus_bundle = build_real_corpus()
    rows = corpus_bundle["corpus_rows"]
    crawl_stats = corpus_bundle["crawl_stats"]

    if len(rows) < 10 or len({r["domain"] for r in rows}) < 3:
        raise RuntimeError(
            f"Insufficient real pages crawled ({len(rows)} pages across {len({r['domain'] for r in rows})} domains)."
        )

    model_path = PROJECT_ROOT / "models" / "extractability_lr_model.json"
    full_eval = train_and_evaluate_suite(
        rows=rows,
        feature_names=STRUCTURAL_TECH_FEATURES,
        target_col="high_extractability_tier",
        n_splits=4,
        save_model_path=model_path,
    )

    # Ablation studies across distinct structural feature groups
    ablation_groups = {
        "technical_metadata_only": [
            "response_time_ms",
            "title_length",
            "meta_description_length",
            "has_canonical",
            "internal_link_count",
            "image_alt_ratio",
        ],
        "heading_and_dom_only": [
            "heading_hierarchy_valid",
            "h1_count",
            "h2_count",
            "h3_count",
            "main_to_boilerplate_ratio",
        ],
        "schema_and_policy_only": [
            "json_ld_valid_count",
            "sitemap_available",
            "robots_txt_available",
            "llms_txt_available",
            "ai_bots_allowed_ratio",
        ],
        "full_structural_features": STRUCTURAL_TECH_FEATURES,
    }

    ablation_results: Dict[str, Any] = {}
    for group_name, feats in ablation_groups.items():
        res = train_and_evaluate_suite(
            rows=rows,
            feature_names=feats,
            target_col="high_extractability_tier",
            n_splits=4,
        )
        ablation_results[group_name] = {
            "logistic_regression": res["model_comparison"]["logistic_regression"],
            "random_forest": res["model_comparison"]["random_forest"],
        }

    # Domain-wise error analysis using out-of-fold Random Forest predictions
    oof_rf = full_eval["oof_predictions"]["random_forest"]
    domain_errors: Dict[str, Dict[str, Any]] = {}
    for row, prob in zip(rows, oof_rf):
        dom = row["domain"]
        entry = domain_errors.setdefault(
            dom, {"n_pages": 0, "positives": 0, "correct": 0, "false_positives": 0, "false_negatives": 0}
        )
        entry["n_pages"] += 1
        yt = int(row["high_extractability_tier"])
        pred = 1 if prob >= 0.5 else 0
        entry["positives"] += yt
        if yt == pred:
            entry["correct"] += 1
        elif pred == 1 and yt == 0:
            entry["false_positives"] += 1
        else:
            entry["false_negatives"] += 1

    for dom, stats in domain_errors.items():
        stats["accuracy"] = round(stats["correct"] / max(1, stats["n_pages"]), 4)

    total_attempted = sum((s.get("pages_audited", 0) + s.get("pages_failed", 0)) for s in crawl_stats)
    total_audited = sum(s.get("pages_audited", 0) for s in crawl_stats)
    crawl_success_rate = round(total_audited / max(1, total_attempted), 4)

    summary = {
        "task_disclosure": (
            "Model predicts 'high_extractability_tier' from non-leaking structural & technical signals "
            "across real crawled websites (domain-grouped CV). Distinguish from live AI citation prediction, "
            "which requires logged external AI query ground truth via ml_citation_observations."
        ),
        "crawl_success_rate": crawl_success_rate,
        "total_audited_pages": len(rows),
        "distinct_domains": len({r["domain"] for r in rows}),
        "crawl_stats": crawl_stats,
        "model_comparison": full_eval["model_comparison"],
        "domain_folds": full_eval["domain_folds"],
        "ablation_study": ablation_results,
        "permutation_importance": full_eval["permutation_importance"],
        "lr_coefficients": full_eval["lr_coefficients"],
        "domain_error_analysis": domain_errors,
    }

    out_json = PROJECT_ROOT / "experiments" / "results" / "benchmark_results.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Saved real experimental benchmark to %s", out_json)
    return summary


if __name__ == "__main__":
    result = run_benchmark_and_ablations()
    print(json.dumps({
        "total_audited_pages": result["total_audited_pages"],
        "distinct_domains": result["distinct_domains"],
        "crawl_success_rate": result["crawl_success_rate"],
        "model_comparison": result["model_comparison"],
    }, indent=2))
