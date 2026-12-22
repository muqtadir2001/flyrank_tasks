export interface AuditRunSummary {
  run_id: string;
  seed_url: string;
  domain: string;
  max_depth: number;
  max_pages: number;
  status: string;
  pages_discovered: number;
  pages_audited: number;
  pages_failed: number;
  pages_filtered: number;
  overall_readiness_score: number | null;
  confidence_index: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface CrawlerPolicy {
  user_agent: string;
  robots_directive: string;
  matched_rule: string | null;
}

export interface ScoreDeduction {
  category: string;
  metric_name: string;
  points_deducted: number;
  max_points: number;
  evidence: string;
}

export interface Recommendation {
  category: string;
  severity: 'high' | 'medium' | 'low';
  problem_description: string;
  evidence: string;
  explanation: string;
  recommended_solution: string;
  expected_improvement: string;
  suggested_snippet: string | null;
}

export interface MLPrediction {
  task: string;
  predicted_probability: number;
  predicted_class: number;
  confidence: number;
  top_feature_contributions: {feature: string; log_odds_contribution: number}[];
}

export interface PageAuditDetail {
  id: number;
  url: string;
  domain: string;
  depth: number;
  discovery_source: string;
  status: string;
  http_status_code: number | null;
  final_url: string | null;
  redirect_chain: string[];
  is_indexable: number | null;
  failure_reason: string | null;
  response_time_ms: number | null;
  title: string | null;
  title_length: number;
  meta_description: string | null;
  meta_description_length: number;
  canonical_url: string | null;
  heading_counts: Record<string, number>;
  heading_hierarchy_valid: number;
  internal_link_count: number;
  image_count: number;
  images_with_alt_count: number;
  json_ld_blocks_found: number;
  json_ld_valid_count: number;
  schema_types: string[];
  sitemap_available: number;
  robots_txt_available: number;
  llms_txt_available: number;
  extraction_succeeded: number;
  extracted_word_count: number;
  main_to_boilerplate_ratio: number;
  readability_flesch_ease: number | null;
  heading_organization_score: number;
  answer_completeness_score: number;
  information_clarity_score: number;
  entity_count: number;
  factual_claim_count: number;
  external_citation_count: number;
  source_attribution_present: number;
  semantic_coherence_score: number | null;
  is_available: number;
  unavailable_reason: string | null;
  overall_score: number | null;
  confidence_index: number;
  technical_accessibility_score: number | null;
  structured_data_quality_score: number | null;
  content_extractability_score: number | null;
  information_citation_quality_score: number | null;
  ai_crawler_policy_score: number | null;
  deductions: ScoreDeduction[];
  ai_crawler_policies: CrawlerPolicy[];
  recommendations: Recommendation[];
  ml_prediction?: MLPrediction | null;
}

export interface FullAuditReport {
  run: AuditRunSummary;
  pages: PageAuditDetail[];
}

export interface BenchmarkMetrics {
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
  pr_auc: number;
  ndcg_at_10: number;
  tp: number;
  fp: number;
  tn: number;
  fn: number;
}

export interface BenchmarkResults {
  task_disclosure: string;
  crawl_success_rate: number;
  total_audited_pages: number;
  distinct_domains: number;
  crawl_stats: {
    domain?: string;
    seed_url: string;
    pages_discovered?: number;
    pages_audited?: number;
    pages_failed?: number;
    pages_filtered?: number;
    overall_readiness_score?: number | null;
  }[];
  model_comparison: Record<string, BenchmarkMetrics>;
  domain_folds: {
    fold: number;
    held_out_domains: string[];
    n_pages: number;
    positive_rate: number;
    rf_roc_auc: number;
    rf_f1: number;
  }[];
  ablation_study: Record<
    string,
    {
      logistic_regression: BenchmarkMetrics;
      random_forest: BenchmarkMetrics;
    }
  >;
  permutation_importance: {feature: string; importance_auc_drop: number}[];
  lr_coefficients: {feature: string; coefficient: number}[];
  domain_error_analysis: Record<
    string,
    {
      n_pages: number;
      positives: number;
      correct: number;
      false_positives: number;
      false_negatives: number;
      accuracy: number;
    }
  >;
}

export interface CitationObservation {
  observation_id: string;
  domain: string;
  page_url: string;
  query_text: string;
  ai_platform: string;
  model_identifier: string;
  observed_at: string;
  retrieved_in_search: number;
  cited_in_answer: number;
  readiness_score_at_observation: number | null;
  run_number: number;
  notes: string | null;
}
