-- Relational schema for AI Website Readiness & Generative Search Visibility System
-- Compatible with SQLite 3.40+ (and adaptable to PostgreSQL for production)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS audit_runs (
    run_id TEXT PRIMARY KEY,
    seed_url TEXT NOT NULL,
    domain TEXT NOT NULL,
    max_depth INTEGER NOT NULL CHECK (max_depth >= 0),
    max_pages INTEGER NOT NULL CHECK (max_pages >= 1),
    status TEXT NOT NULL,
    pages_discovered INTEGER NOT NULL DEFAULT 0,
    pages_audited INTEGER NOT NULL DEFAULT 0,
    pages_failed INTEGER NOT NULL DEFAULT 0,
    pages_filtered INTEGER NOT NULL DEFAULT 0,
    overall_readiness_score REAL,
    confidence_index REAL,
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS crawl_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    url TEXT NOT NULL,
    normalized_url TEXT NOT NULL,
    domain TEXT NOT NULL,
    depth INTEGER NOT NULL,
    discovery_source TEXT NOT NULL,
    status TEXT NOT NULL,
    http_status_code INTEGER,
    final_url TEXT,
    redirect_chain_json TEXT NOT NULL DEFAULT '[]',
    content_type TEXT,
    is_indexable INTEGER,
    failure_reason TEXT,
    response_time_ms REAL,
    crawled_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES audit_runs(run_id) ON DELETE CASCADE,
    UNIQUE (run_id, normalized_url)
);

CREATE TABLE IF NOT EXISTS technical_audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crawl_record_id INTEGER NOT NULL UNIQUE,
    title TEXT,
    title_length INTEGER NOT NULL DEFAULT 0,
    meta_description TEXT,
    meta_description_length INTEGER NOT NULL DEFAULT 0,
    canonical_url TEXT,
    robots_meta_json TEXT NOT NULL DEFAULT '[]',
    heading_counts_json TEXT NOT NULL DEFAULT '{}',
    heading_hierarchy_valid INTEGER NOT NULL DEFAULT 0,
    internal_link_count INTEGER NOT NULL DEFAULT 0,
    image_count INTEGER NOT NULL DEFAULT 0,
    images_with_alt_count INTEGER NOT NULL DEFAULT 0,
    json_ld_blocks_found INTEGER NOT NULL DEFAULT 0,
    json_ld_valid_count INTEGER NOT NULL DEFAULT 0,
    schema_types_json TEXT NOT NULL DEFAULT '[]',
    sitemap_available INTEGER NOT NULL DEFAULT 0,
    robots_txt_available INTEGER NOT NULL DEFAULT 0,
    llms_txt_available INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (crawl_record_id) REFERENCES crawl_records(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS crawler_policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crawl_record_id INTEGER NOT NULL,
    user_agent TEXT NOT NULL,
    robots_directive TEXT NOT NULL,
    matched_rule TEXT,
    FOREIGN KEY (crawl_record_id) REFERENCES crawl_records(id) ON DELETE CASCADE,
    UNIQUE (crawl_record_id, user_agent)
);

CREATE TABLE IF NOT EXISTS content_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crawl_record_id INTEGER NOT NULL UNIQUE,
    extraction_succeeded INTEGER NOT NULL DEFAULT 0,
    extracted_word_count INTEGER NOT NULL DEFAULT 0,
    main_to_boilerplate_ratio REAL NOT NULL DEFAULT 0.0,
    readability_flesch_ease REAL,
    heading_organization_score REAL NOT NULL DEFAULT 0.0,
    answer_completeness_score REAL NOT NULL DEFAULT 0.0,
    information_clarity_score REAL NOT NULL DEFAULT 0.0,
    entity_count INTEGER NOT NULL DEFAULT 0,
    factual_claim_count INTEGER NOT NULL DEFAULT 0,
    external_citation_count INTEGER NOT NULL DEFAULT 0,
    source_attribution_present INTEGER NOT NULL DEFAULT 0,
    semantic_coherence_score REAL,
    failure_reason TEXT,
    FOREIGN KEY (crawl_record_id) REFERENCES crawl_records(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS readiness_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crawl_record_id INTEGER NOT NULL UNIQUE,
    is_available INTEGER NOT NULL DEFAULT 1,
    unavailable_reason TEXT,
    overall_score REAL,
    confidence_index REAL NOT NULL,
    technical_accessibility_score REAL,
    structured_data_quality_score REAL,
    content_extractability_score REAL,
    information_citation_quality_score REAL,
    ai_crawler_policy_score REAL,
    deductions_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (crawl_record_id) REFERENCES crawl_records(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crawl_record_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    problem_description TEXT NOT NULL,
    evidence TEXT NOT NULL,
    explanation TEXT NOT NULL,
    recommended_solution TEXT NOT NULL,
    expected_improvement TEXT NOT NULL,
    suggested_snippet TEXT,
    FOREIGN KEY (crawl_record_id) REFERENCES crawl_records(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ml_citation_observations (
    observation_id TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    page_url TEXT NOT NULL,
    query_text TEXT NOT NULL,
    ai_platform TEXT NOT NULL,
    model_identifier TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    retrieved_in_search INTEGER NOT NULL CHECK (retrieved_in_search IN (0, 1)),
    cited_in_answer INTEGER NOT NULL CHECK (cited_in_answer IN (0, 1)),
    readiness_score_at_observation REAL,
    run_number INTEGER NOT NULL DEFAULT 1,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_crawl_records_run_status ON crawl_records(run_id, status);
CREATE INDEX IF NOT EXISTS idx_ml_observations_domain ON ml_citation_observations(domain);
