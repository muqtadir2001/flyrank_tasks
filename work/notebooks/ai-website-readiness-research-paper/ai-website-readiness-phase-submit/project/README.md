# AI-Powered Website Readiness and Generative Search Visibility Prediction System

A complete, modular Python & Web research platform for crawling websites, auditing technical and AI crawler policies, analyzing NLP content extractability, computing evidence-based readiness scores, running domain-grouped ML benchmarks, generating actionable remediation snippets, and exporting PDF/CSV reports.

## Architecture

- `app/crawler/` — Bounded multi-page BFS crawler discovering URLs via `sitemap.xml`, internal links, `robots.txt`, and canonical tags while separating `SUCCESS`, `FILTERED_*`, and `FAILED_*` states.
- `app/audit/` — Technical HTML, Schema.org JSON-LD validator, `llms.txt` detector, and 6-agent AI crawler policy evaluator (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`).
- `app/extractors/` — Main-content vs. boilerplate isolation, Flesch Reading Ease, heading organization, answer completeness, information clarity, entity/claim detection, external citation count, and TF-IDF semantic coherence.
- `app/scoring/` — 100-point transparent rubric across 5 categories with deduction evidence, missing-data confidence index, and explicit unavailable-page handling (`None` instead of silent `0`).
- `app/ml/` — Pure-Python Logistic Regression, Random Forest, Gradient Boosting, and Hybrid ensemble with domain-grouped CV (`GroupKFold`), permutation importance, local log-odds attribution, and controlled AI citation observation protocol.
- `app/recommendations/` — Evidence-grounded fixes with copyable JSON-LD, meta, `robots.txt`, and `llms.txt` snippets.
- `app/reports/` — CSV and pure-Python PDF 1.4 exporters.
- `experiments/run_experiments.py` — Reproducible real-website benchmark across 10 domains (55 audited pages).

## Execution Commands

Run all automated tests:
```bash
python3 -m unittest discover -s project/tests -v
```

Run a live website audit from CLI:
```bash
PYTHONPATH=project python3 -m app.pipeline --url https://example.com --max-depth 2 --max-pages 10
```

Reproduce the 10-domain experimental benchmark & ablation study:
```bash
PYTHONPATH=project python3 project/experiments/run_experiments.py
```

Optional standalone Python services (after `pip install -r project/requirements.txt`):
```bash
PYTHONPATH=project uvicorn app.api:app --reload
PYTHONPATH=project streamlit run project/app/dashboard/streamlit_app.py
```

## Research paper and public benchmark

The research paper is authored in `paper/index.html` at the repository root. The GitHub Pages workflow publishes the paper and a selected, public-safe subset of the project under `project/` so that the paper's artifact links work. The processed benchmark CSV uses pseudonymous domain groups and omits page URLs and run IDs. The populated local SQLite database is intentionally excluded from public release; the schema is retained.

The reported model comparison uses fixed Logistic Regression regularization (C=1.0), fold-local preprocessing, and four domain-grouped validation folds. The rule-based readiness and hybrid comparisons are not reported as fair baselines because the composite readiness score overlaps the target definition. See `docs/RESEARCH_EVALUATION_NOTES.md` for the evaluation boundary and `notebooks/capstone_reproduction.ipynb` for a reproducibility walkthrough.
