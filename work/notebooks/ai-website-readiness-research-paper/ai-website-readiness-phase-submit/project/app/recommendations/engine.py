"""Module 7: Evidence-Backed Recommendation Engine."""

from __future__ import annotations

import json
from typing import List

from app.core.schemas import (
    ContentExtractabilityRecord,
    CrawlStatus,
    PageCrawlRecord,
    PolicyDirective,
    ReadinessScoreReport,
    RecommendationItem,
    Severity,
    TechnicalAuditRecord,
)


class RecommendationEngine:
    """Generates evidence-grounded remediation guidance and ready-to-review snippets."""

    def generate(
        self,
        crawl: PageCrawlRecord,
        tech: TechnicalAuditRecord,
        content: ContentExtractabilityRecord,
        score: ReadinessScoreReport,
    ) -> List[RecommendationItem]:
        items: List[RecommendationItem] = []

        if crawl.status != CrawlStatus.SUCCESS:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="technical_accessibility",
                    severity=Severity.HIGH,
                    problem_description="Page could not be crawled or retrieved for auditing.",
                    evidence=f"Status={crawl.status.value}, HTTP={crawl.http_status_code}, Reason={crawl.failure_reason}",
                    explanation="Automated search and AI retrieval pipelines cannot extract or cite pages that return HTTP errors, timeouts, or block access.",
                    recommended_solution="Verify server availability, resolve HTTP 4xx/5xx responses, or review firewall/robots rules if indexing is intended.",
                    expected_improvement="Restores page eligibility for discovery, technical auditing, and readiness scoring.",
                )
            )
            return items

        if crawl.is_indexable is False:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="technical_accessibility",
                    severity=Severity.HIGH,
                    problem_description="Page is marked non-indexable via noindex directive.",
                    evidence=f"Detected directives: {tech.robots_meta_directives}",
                    explanation="Search and generative retrieval indexes exclude pages carrying a noindex directive.",
                    recommended_solution="Remove 'noindex' from the meta robots tag or X-Robots-Tag header if the page should appear in AI search.",
                    expected_improvement="+7.0 points in Technical Accessibility.",
                    suggested_snippet='<meta name="robots" content="index, follow" />',
                )
            )

        if not tech.title or tech.title_length < 10 or tech.title_length > 75:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="technical_accessibility",
                    severity=Severity.MEDIUM,
                    problem_description="Missing or sub-optimal <title> tag.",
                    evidence=f"Title='{tech.title or 'None'}' (length={tech.title_length} chars)",
                    explanation="Clear 10-75 character titles anchor entity disambiguation and retrieval snippet alignment.",
                    recommended_solution="Add a concise, descriptive <title> summarizing the primary topic and entity.",
                    expected_improvement="Up to +5.0 points in Technical Accessibility.",
                    suggested_snippet="<title>Descriptive Page Topic | Organization Name</title>",
                )
            )

        if not tech.meta_description:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="technical_accessibility",
                    severity=Severity.MEDIUM,
                    problem_description="Missing meta description.",
                    evidence="No <meta name='description'> element found in <head>.",
                    explanation="Meta descriptions provide a deterministic high-level summary for snippet extraction and document classification.",
                    recommended_solution="Add a 120-160 character meta description summarizing the page's core factual answer.",
                    expected_improvement="+4.0 points in Technical Accessibility.",
                    suggested_snippet=f'<meta name="description" content="Concise factual summary of {tech.title or crawl.url}." />',
                )
            )

        if not tech.canonical_url:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="technical_accessibility",
                    severity=Severity.MEDIUM,
                    problem_description="Missing canonical link element.",
                    evidence=f"No <link rel='canonical'> found on {crawl.url}.",
                    explanation="Canonical tags consolidate duplicate query-parameter or trailing-slash URLs into one authoritative citation target.",
                    recommended_solution="Declare a self-referencing canonical URL in the document <head>.",
                    expected_improvement="+4.0 points in Technical Accessibility.",
                    suggested_snippet=f'<link rel="canonical" href="{crawl.final_url or crawl.url}" />',
                )
            )

        if tech.json_ld_blocks_found == 0 or tech.json_ld_valid_count < tech.json_ld_blocks_found:
            schema_skeleton = {
                "@context": "https://schema.org",
                "@type": "WebPage",
                "name": tech.title or "Page Title",
                "description": tech.meta_description or "Concise factual description of the page.",
                "url": crawl.final_url or crawl.url,
            }
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="structured_data_quality",
                    severity=Severity.HIGH,
                    problem_description="Missing or invalid Schema.org JSON-LD structured data.",
                    evidence=f"Found {tech.json_ld_blocks_found} JSON-LD blocks ({tech.json_ld_valid_count} valid).",
                    explanation="Valid JSON-LD explicitly exposes page entities, authorship, and publication metadata to automated extractors.",
                    recommended_solution="Embed a valid application/ld+json block using WebPage, Article, or FAQPage Schema.org types.",
                    expected_improvement="Up to +16.0 points in Structured Data Quality.",
                    suggested_snippet=f'<script type="application/ld+json">\n{json.dumps(schema_skeleton, indent=2)}\n</script>',
                )
            )

        if not tech.heading_hierarchy_valid:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="content_extractability",
                    severity=Severity.MEDIUM,
                    problem_description="Broken or incomplete heading hierarchy.",
                    evidence=f"Heading counts={tech.heading_counts}, valid_hierarchy={tech.heading_hierarchy_valid}",
                    explanation="A single <h1> followed by sequential <h2>/<h3> sections helps chunkers segment answers accurately.",
                    recommended_solution="Ensure exactly one <h1> exists and avoid skipping heading levels (e.g., jumping from <h1> to <h4>).",
                    expected_improvement="Up to +4.2 points in Content Extractability.",
                )
            )

        if content.extraction_succeeded and content.external_citation_count == 0 and not content.source_attribution_present:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="information_citation_quality",
                    severity=Severity.MEDIUM,
                    problem_description="Lacks external source citations and author/date attribution.",
                    evidence=f"external_citations={content.external_citation_count}, attribution={content.source_attribution_present}",
                    explanation="Verifiable external references and explicit publication metadata strengthen information trustworthiness.",
                    recommended_solution="Include <time> or article:published_time metadata, author attribution, and links to primary sources.",
                    expected_improvement="Up to +7.0 points in Information & Citation Quality.",
                    suggested_snippet='<meta name="author" content="Author Name" />\n<meta property="article:published_time" content="2026-01-15" />',
                )
            )

        disallowed = [
            p.user_agent
            for p in tech.ai_crawler_policies
            if p.robots_directive == PolicyDirective.DISALLOWED
        ]
        if disallowed:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="ai_crawler_policy",
                    severity=Severity.HIGH,
                    problem_description="One or more AI search user agents are disallowed in robots.txt.",
                    evidence=f"Disallowed agents: {', '.join(disallowed)}",
                    explanation="Blocking retrieval bots (such as OAI-SearchBot or PerplexityBot) restricts automated discovery unless intentional.",
                    recommended_solution="Review robots.txt rules to align crawl policy with your intended AI search visibility.",
                    expected_improvement="Restores up to +9.0 points in AI Crawler Policy if intentional access is desired.",
                    suggested_snippet="User-agent: OAI-SearchBot\nAllow: /\n\nUser-agent: PerplexityBot\nAllow: /",
                )
            )

        if not tech.llms_txt_available:
            items.append(
                RecommendationItem(
                    page_url=crawl.url,
                    category="ai_crawler_policy",
                    severity=Severity.LOW,
                    problem_description="No /llms.txt index guide found at domain root.",
                    evidence=f"GET {crawl.domain}/llms.txt did not return HTTP 200.",
                    explanation="An llms.txt Markdown index offers LLM agents a concise, structured map of high-value documentation pages.",
                    recommended_solution="Publish a concise /llms.txt file listing canonical documentation and reference endpoints.",
                    expected_improvement="+3.0 points in AI Crawler Policy.",
                    suggested_snippet=f"# {crawl.domain}\n\n> Concise overview of authoritative resources.\n\n## Key Pages\n- [Home]({crawl.url})",
                )
            )

        return items
