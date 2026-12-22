# Phase 1: Requirements Analysis and System Architecture

## 1. Problem Statement & Scientific Boundary

Generative search engines (ChatGPT Search, Perplexity, Claude, Google AI Overviews) discover, retrieve, extract, and synthesize web content differently from classical ten-blue-link search engines. Websites face two distinct challenges:

- **Technical & Semantic Readiness**: Can an automated agent legally access the page (`robots.txt`), parse its DOM cleanly, verify Schema.org entities (`JSON-LD`), and extract well-attributed factual prose?
- **Generative Search Visibility**: Under real user queries, does an AI answer engine actually retrieve and cite the URL?

**Scientific Boundary Rule**: A readiness score of 95/100 measures observable page engineering quality; it is **not** ground-truth citation probability. Citation depends on query intent, domain authority, retrieval corpus coverage, freshness, and stochastic LLM synthesis. Therefore, the database and ML pipeline store readiness features separately from observed retrieval/citation ground-truth outcomes.

## 2. Requirements Traceability Matrix

| ID | Module | Requirement | Acceptance Criterion | Target Phase |
| :--- | :--- | :--- | :--- | :--- |
| REQ-01 | Crawler | Discover URLs via `sitemap.xml`, internal links, `robots.txt`, canonical tags | Bounded BFS/crawl with depth & page caps, URL normalization, no loops | Phase 2 |
| REQ-02 | Crawler | Distinguish failed pages from policy/type-filtered pages | Explicit `CrawlStatus` enum (`FAILED_*` vs `FILTERED_*`) per URL | Phase 1 & 2 |
| REQ-03 | Technical Audit | Audit metadata, headings, alt tags, JSON-LD, `llms.txt`, 6 AI bots | Evaluates `GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended` | Phase 3 |
| REQ-04 | Extractors | Main-content isolation, readability, entity/claim/citation signals | Documented formulas; never relies on keyword density alone | Phase 4 |
| REQ-05 | Scoring | Transparent 100-pt rubric across 5 weighted categories | Every deduction cites evidence; failed pages return `None` + reason, never silent `0` | Phase 5 |
| REQ-06 | Dataset | Controlled AI query observation protocol & labelling | Records platform, model, date, query, response, cited URLs, domain group | Phase 6 |
| REQ-07 | ML Engine | Predict retrieval & citation likelihood without leakage | Domain-grouped train/val/test (`GroupKFold`), LR baseline vs RF/GB | Phase 7 |
| REQ-08 | Evaluation | Reproducible benchmark & ablation study | Precision, Recall, F1, ROC-AUC, PR-AUC, NDCG, error analysis | Phase 8 |
| REQ-09 | Recommendations | Evidence-backed fixes + suggested JSON-LD/meta snippets | Never modifies target websites automatically | Phase 9 |
| REQ-10 | Dashboard | Interactive audit submission, comparison, PDF/CSV export | Live crawl progress, category breakdown, ML confidence & evidence | Phase 10 |

## 3. Scoring Rubric Specification (100 Points Total)

| Category | Weight | Core Evaluation Dimensions |
| :--- | :---: | :--- |
| 1. Technical Accessibility | 25 | HTTP 2xx availability, indexability (`noindex` check), canonical validity, title & meta description hygiene, response latency |
| 2. Structured Data Quality | 20 | JSON-LD presence, syntax validity, Schema.org `@type` richness, required entity properties, `sitemap.xml` availability |
| 3. Content Extractability | 25 | Main-to-boilerplate text ratio, heading hierarchy (`H1`–`H3`), readability, answer completeness, semantic coherence |
| 4. Information & Citation Quality | 15 | Named entity clarity, verifiable factual claim density, external references/citations, author/date attribution |
| 5. AI Crawler Policy | 15 | `robots.txt` accessibility & clarity across 6 AI user agents, `llms.txt` presence, HTTP vs robots alignment |

**Missing-Data Policy**:
- If a page fails to fetch (`FAILED_HTTP`, `FAILED_TIMEOUT`, `FAILED_CONNECTION`), `is_available = False`, `overall_score = None`, and `unavailable_reason` is reported.
- If a single sub-metric cannot be computed (e.g., short text for readability), it is excluded from the denominator and `confidence_index` (0.0–1.0) reflects the fraction of observable metrics.

## 4. Machine Learning Experimental Design

- **Primary Prediction Targets**:
  - `retrieved_in_search` (binary): Whether the page appeared in the AI search engine's retrieved grounding set for the query.
  - `cited_in_answer` (binary): Whether the URL was explicitly cited in the generated answer.
- **Fallback Target (if citation labels are sparse)**: Human-annotated `extractability_quality` tier, strictly labeled as quality classification rather than live citation prediction.
- **Leakage Prevention**: All splits (`GroupShuffleSplit` / `StratifiedGroupKFold`) group by `domain` so pages from the same website never span both training and evaluation sets.
- **Model Progression**: Logistic Regression (interpretable baseline) -> Random Forest -> Gradient Boosting / XGBoost (only if justified by PR-AUC / ROC-AUC gain on held-out domains).
