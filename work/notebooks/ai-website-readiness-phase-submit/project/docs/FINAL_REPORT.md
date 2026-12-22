# Research Methodology & Experimental Evaluation Report

## 1. Scientific Scope & Problem Formulation

This project evaluates how effectively websites and individual webpages can be discovered, parsed, extracted, and cited by generative AI search and answer engines.

A foundational methodological principle governs the system:

- **Technical & Content Readiness** is an intrinsic, auditable property of a website (HTTP availability, `robots.txt` policies, `JSON-LD` validity, heading hierarchy, main-content extractability, entity density, and external attributions).
- **Generative Search Visibility (Citation Likelihood)** is an extrinsic stochastic outcome observed when real AI answer systems execute retrieval and synthesis on live queries.

Accordingly, readiness scores never claim guaranteed AI citations. Observed AI citations are persisted in a dedicated table (`ml_citation_observations`) storing platform, model identifier, date, query text, run number, retrieval outcome, and citation outcome.

## 2. Scoring Methodology (100-Point Rubric)

| Category | Max Weight | Sub-Metrics & Evidence Rules |
| :--- | :---: | :--- |
| Technical Accessibility | 25.0 | Indexability (`noindex` check: 7), `<title>` presence & 10–75 char window (5), meta description (4), canonical link (4), image `alt` coverage >=80% (3), response latency <=2000ms (2). |
| Structured Data Quality | 20.0 | JSON-LD presence & strict JSON validity (12), Schema.org `@type` richness (4), domain `sitemap.xml` availability (4). |
| Content Extractability | 25.0 | Main-to-boilerplate ratio >=0.35 (6), heading organization score (6), answer completeness (7), information clarity (3), Flesch Reading Ease 35–85 (3; proportional scaling when text < 30 words). |
| Information & Citation Quality | 15.0 | Named entities/acronyms >=5 (4), quantitative/dated factual claims >=3 (4), external reference links >=2 (4), author/date/`<time>` attribution (3). |
| AI Crawler Policy | 15.0 | `robots.txt` presence (3), permissions across `GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended` (9), `/llms.txt` availability (3). |

**Unavailable Page Policy**: Pages failing HTTP/timeout/connection or filtered by `robots.txt` receive `is_available = False` and `overall_score = None` with the explicit failure reason—never a silent `0`.

## 3. Reproducible Experimental Results (Real Crawled Corpus)

Experiments were executed live via `experiments/run_experiments.py` across **10 publicly accessible reference domains**, auditing **55 webpages** with a **100.0% recorded crawl success rate** on attempted URLs. Hostnames and page URLs are omitted from the public benchmark release; domain groups are pseudonymized.

### Non-Leaking Prediction Task
Because automated unauthenticated crawls cannot query third-party commercial AI answer engines at scale without user query logs, the benchmark trains domain-grouped models (four custom domain-grouped folds, grouped by `domain`) to predict **`high_extractability_tier`** (derived from downstream prose completeness, clarity, and external citation attribution) strictly from **upstream technical, metadata, schema, and DOM structural signals** (`STRUCTURAL_TECH_FEATURES`), preventing target leakage.

### Model Comparison (Out-of-Fold Domain-Grouped Evaluation)

| System | Accuracy | Precision | Recall | F1-Score | ROC-AUC | PR-AUC | NDCG@10 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Majority-class reference | 0.6545 | — | — | — | — | — | — |
| Logistic Regression (structural baseline) | 0.6909 | 0.7436 | 0.8056 | 0.7733 | 0.6652 | 0.7386 | 0.5658 |
| Random Forest (35 trees) | 0.7636 | 0.7949 | 0.8611 | 0.8267 | 0.8538 | 0.9018 | 0.9216 |
| Gradient Boosting (40 trees) | **0.8182** | **0.8250** | **0.9167** | **0.8684** | **0.8757** | **0.9019** | **0.9052** |

### Key Findings & Limitations

**Baseline integrity note:** the earlier rule-based and hybrid comparisons used `overall_readiness_score`, which includes downstream content-quality components overlapping the proxy target. Those two comparisons are excluded from the paper-level claims. Logistic Regression is the structural-feature baseline; a majority-class reference is included for context. Logistic Regression regularization is fixed at C=1.0 rather than selected using an outer validation fold.

1. **Non-linear tree ensembles outperform the linear baseline**: With fixed hyperparameters and fold-local preprocessing, Gradient Boosting improves out-of-fold ROC-AUC from `0.6652` (Logistic Regression) to `0.8757` on this small corpus. This is an exploratory result, not evidence of broad production generalization.
2. **Ablation insights**: The saved ablation runs are exploratory and should be rerun after any data or evaluation changes before being treated as confirmatory evidence.
3. **Limitations**: Crawling respects `robots.txt` and skips client-side JavaScript execution (SPAs). Furthermore, `high_extractability_tier` evaluates structural readiness rather than observed commercial LLM citation rates until `ml_citation_observations` are populated under controlled query protocols.
