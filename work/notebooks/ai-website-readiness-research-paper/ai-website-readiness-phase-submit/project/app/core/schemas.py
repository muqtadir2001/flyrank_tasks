"""Strongly-typed domain schemas defining module boundaries across Phases 1-10."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CrawlStatus(str, Enum):
    """Explicitly separates successful, filtered (policy/type), and failed crawls."""

    DISCOVERED = "discovered"
    SUCCESS = "success"
    FILTERED_ROBOTS = "filtered_robots"
    FILTERED_NON_HTML = "filtered_non_html"
    FILTERED_DEPTH_OR_LIMIT = "filtered_depth_or_limit"
    SKIPPED_DUPLICATE = "skipped_duplicate"
    FAILED_HTTP = "failed_http"
    FAILED_TIMEOUT = "failed_timeout"
    FAILED_CONNECTION = "failed_connection"
    FAILED_PARSE = "failed_parse"

    @property
    def is_failed(self) -> bool:
        return self in {
            CrawlStatus.FAILED_HTTP,
            CrawlStatus.FAILED_TIMEOUT,
            CrawlStatus.FAILED_CONNECTION,
            CrawlStatus.FAILED_PARSE,
        }

    @property
    def is_filtered(self) -> bool:
        return self in {
            CrawlStatus.FILTERED_ROBOTS,
            CrawlStatus.FILTERED_NON_HTML,
            CrawlStatus.FILTERED_DEPTH_OR_LIMIT,
            CrawlStatus.SKIPPED_DUPLICATE,
        }


class DiscoverySource(str, Enum):
    SEED = "seed"
    SITEMAP = "sitemap"
    INTERNAL_LINK = "internal_link"
    CANONICAL = "canonical"


class PolicyDirective(str, Enum):
    """Distinguishes robots.txt rules from actual HTTP reachability."""

    ALLOWED = "allowed"
    DISALLOWED = "disallowed"
    UNSPECIFIED = "unspecified"
    ROBOTS_UNAVAILABLE = "robots_unavailable"


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class PageCrawlRecord:
    url: str
    normalized_url: str
    domain: str
    depth: int
    discovery_source: DiscoverySource
    status: CrawlStatus
    http_status_code: Optional[int] = None
    final_url: Optional[str] = None
    redirect_chain: List[str] = field(default_factory=list)
    content_type: Optional[str] = None
    is_indexable: Optional[bool] = None
    failure_reason: Optional[str] = None
    response_time_ms: Optional[float] = None
    crawled_at: str = field(default_factory=utc_now_iso)


@dataclass
class CrawlerPolicyResult:
    user_agent: str
    robots_directive: PolicyDirective
    matched_rule: Optional[str] = None
    note: str = (
        "robots.txt directive only; does not verify external platform crawl frequency or citation."
    )


@dataclass
class TechnicalAuditRecord:
    page_url: str
    http_status_code: Optional[int]
    title: Optional[str] = None
    title_length: int = 0
    meta_description: Optional[str] = None
    meta_description_length: int = 0
    canonical_url: Optional[str] = None
    robots_meta_directives: List[str] = field(default_factory=list)
    heading_counts: Dict[str, int] = field(default_factory=dict)
    heading_hierarchy_valid: bool = False
    internal_link_count: int = 0
    image_count: int = 0
    images_with_alt_count: int = 0
    json_ld_blocks_found: int = 0
    json_ld_valid_count: int = 0
    schema_types: List[str] = field(default_factory=list)
    sitemap_available: bool = False
    robots_txt_available: bool = False
    llms_txt_available: bool = False
    ai_crawler_policies: List[CrawlerPolicyResult] = field(default_factory=list)


@dataclass
class ContentExtractabilityRecord:
    page_url: str
    extraction_succeeded: bool
    extracted_word_count: int = 0
    main_to_boilerplate_ratio: float = 0.0
    readability_flesch_ease: Optional[float] = None
    heading_organization_score: float = 0.0
    answer_completeness_score: float = 0.0
    information_clarity_score: float = 0.0
    entity_count: int = 0
    factual_claim_count: int = 0
    external_citation_count: int = 0
    source_attribution_present: bool = False
    semantic_coherence_score: Optional[float] = None
    failure_reason: Optional[str] = None


@dataclass
class ScoreDeduction:
    metric_name: str
    points_deducted: float
    max_points: float
    evidence: str


@dataclass
class CategoryScore:
    category: str
    raw_score: float
    max_score: float
    data_completeness: float  # 0.0 to 1.0
    deductions: List[ScoreDeduction] = field(default_factory=list)


@dataclass
class ReadinessScoreReport:
    target_url: str
    is_available: bool
    unavailable_reason: Optional[str]
    overall_score: Optional[float]  # None when page could not be crawled (never silent 0)
    confidence_index: float  # 0.0 to 1.0 based on data completeness
    category_scores: Dict[str, CategoryScore] = field(default_factory=dict)
    disclaimer: str = (
        "Technical and content readiness score only; does not guarantee generative AI citation."
    )


@dataclass
class RecommendationItem:
    page_url: str
    category: str
    severity: Severity
    problem_description: str
    evidence: str
    explanation: str
    recommended_solution: str
    expected_improvement: str
    suggested_snippet: Optional[str] = None


@dataclass
class MLObservationRecord:
    """Dataset schema strictly separating readiness features from observed AI citations."""

    observation_id: str
    domain: str
    page_url: str
    query_text: str
    ai_platform: str
    model_identifier: str
    observed_at: str
    retrieved_in_search: int  # 0 or 1 ground-truth observation
    cited_in_answer: int  # 0 or 1 ground-truth observation
    readiness_score_at_observation: Optional[float] = None
    run_number: int = 1
    notes: Optional[str] = None


@dataclass
class AuditRunRecord:
    run_id: str
    seed_url: str
    domain: str
    max_depth: int
    max_pages: int
    status: str
    pages_discovered: int = 0
    pages_audited: int = 0
    pages_failed: int = 0
    pages_filtered: int = 0
    overall_readiness_score: Optional[float] = None
    created_at: str = field(default_factory=utc_now_iso)
    completed_at: Optional[str] = None
