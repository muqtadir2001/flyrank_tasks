"""Module 4: Evidence-Based Readiness Scoring Engine (100-Point Rubric)."""

from __future__ import annotations

from typing import List, Optional

from app.config import ScoringWeights
from app.core.schemas import (
    CategoryScore,
    ContentExtractabilityRecord,
    CrawlStatus,
    PageCrawlRecord,
    PolicyDirective,
    ReadinessScoreReport,
    ScoreDeduction,
    TechnicalAuditRecord,
)


class ReadinessScorer:
    """Computes transparent, evidence-backed readiness scores with missing-data handling."""

    def __init__(self, weights: ScoringWeights) -> None:
        self.weights = weights

    def score_page(
        self,
        crawl: PageCrawlRecord,
        tech: TechnicalAuditRecord,
        content: ContentExtractabilityRecord,
    ) -> ReadinessScoreReport:
        # Never assign a silent 0 to failed or filtered unavailable pages
        if crawl.status != CrawlStatus.SUCCESS:
            reason = crawl.failure_reason or f"Crawl status: {crawl.status.value}"
            return ReadinessScoreReport(
                target_url=crawl.url,
                is_available=False,
                unavailable_reason=reason,
                overall_score=None,
                confidence_index=0.0,
                category_scores={},
            )

        cat_tech = self._score_technical_accessibility(crawl, tech)
        cat_schema = self._score_structured_data(tech)
        cat_content = self._score_content_extractability(content)
        cat_citation = self._score_information_citation(content)
        cat_policy = self._score_ai_crawler_policy(crawl, tech)

        categories = {
            "technical_accessibility": cat_tech,
            "structured_data_quality": cat_schema,
            "content_extractability": cat_content,
            "information_citation_quality": cat_citation,
            "ai_crawler_policy": cat_policy,
        }

        overall = round(sum(c.raw_score for c in categories.values()), 2)
        confidence = round(
            sum(c.data_completeness * c.max_score for c in categories.values()) / 100.0, 4
        )

        return ReadinessScoreReport(
            target_url=crawl.url,
            is_available=True,
            unavailable_reason=None,
            overall_score=overall,
            confidence_index=confidence,
            category_scores=categories,
        )

    def _score_technical_accessibility(
        self, crawl: PageCrawlRecord, tech: TechnicalAuditRecord
    ) -> CategoryScore:
        max_pts = self.weights.technical_accessibility  # 25.0
        deductions: List[ScoreDeduction] = []
        pts = max_pts

        # 1. Indexability (7 pts)
        if crawl.is_indexable is False:
            deductions.append(
                ScoreDeduction(
                    metric_name="indexability",
                    points_deducted=7.0,
                    max_points=7.0,
                    evidence=f"noindex directive detected: {tech.robots_meta_directives}",
                )
            )
            pts -= 7.0

        # 2. Title tag presence & optimal length (5 pts)
        if not tech.title:
            deductions.append(
                ScoreDeduction("page_title", 5.0, 5.0, "Missing <title> element.")
            )
            pts -= 5.0
        elif tech.title_length < 10 or tech.title_length > 75:
            deductions.append(
                ScoreDeduction(
                    "page_title",
                    2.0,
                    5.0,
                    f"Title length {tech.title_length} chars outside recommended 10-75 char window.",
                )
            )
            pts -= 2.0

        # 3. Meta description (4 pts)
        if not tech.meta_description:
            deductions.append(
                ScoreDeduction("meta_description", 4.0, 4.0, "Missing <meta name='description'>.")
            )
            pts -= 4.0
        elif tech.meta_description_length < 40 or tech.meta_description_length > 170:
            deductions.append(
                ScoreDeduction(
                    "meta_description",
                    1.5,
                    4.0,
                    f"Meta description length {tech.meta_description_length} chars outside 40-170 range.",
                )
            )
            pts -= 1.5

        # 4. Canonical URL (4 pts)
        if not tech.canonical_url:
            deductions.append(
                ScoreDeduction("canonical_url", 4.0, 4.0, "Missing <link rel='canonical'> tag.")
            )
            pts -= 4.0

        # 5. Image alt text & response latency (5 pts)
        if tech.image_count > 0:
            alt_ratio = tech.images_with_alt_count / tech.image_count
            if alt_ratio < 0.8:
                loss = round(3.0 * (1.0 - alt_ratio), 2)
                deductions.append(
                    ScoreDeduction(
                        "image_alt_coverage",
                        loss,
                        3.0,
                        f"Only {tech.images_with_alt_count}/{tech.image_count} images have alt text.",
                    )
                )
                pts -= loss

        if crawl.response_time_ms is not None and crawl.response_time_ms > 2000:
            deductions.append(
                ScoreDeduction(
                    "response_latency",
                    2.0,
                    2.0,
                    f"Slow response latency: {crawl.response_time_ms} ms (>2000 ms).",
                )
            )
            pts -= 2.0

        return CategoryScore(
            category="technical_accessibility",
            raw_score=round(max(0.0, pts), 2),
            max_score=max_pts,
            data_completeness=1.0,
            deductions=deductions,
        )

    def _score_structured_data(self, tech: TechnicalAuditRecord) -> CategoryScore:
        max_pts = self.weights.structured_data_quality  # 20.0
        deductions: List[ScoreDeduction] = []
        pts = max_pts

        # JSON-LD presence & validity (12 pts)
        if tech.json_ld_blocks_found == 0:
            deductions.append(
                ScoreDeduction(
                    "json_ld_presence",
                    12.0,
                    12.0,
                    "No <script type='application/ld+json'> structured data blocks detected.",
                )
            )
            pts -= 12.0
        elif tech.json_ld_valid_count < tech.json_ld_blocks_found:
            invalid_n = tech.json_ld_blocks_found - tech.json_ld_valid_count
            deductions.append(
                ScoreDeduction(
                    "json_ld_validity",
                    6.0,
                    6.0,
                    f"{invalid_n} of {tech.json_ld_blocks_found} JSON-LD blocks failed JSON parsing.",
                )
            )
            pts -= 6.0

        # Schema.org types richness (4 pts)
        if tech.json_ld_valid_count > 0 and not tech.schema_types:
            deductions.append(
                ScoreDeduction(
                    "schema_types",
                    4.0,
                    4.0,
                    "Valid JSON-LD found, but no Schema.org @type properties declared.",
                )
            )
            pts -= 4.0

        # Sitemap availability (4 pts)
        if not tech.sitemap_available:
            deductions.append(
                ScoreDeduction(
                    "sitemap_xml",
                    4.0,
                    4.0,
                    "No accessible sitemap.xml discovered on domain.",
                )
            )
            pts -= 4.0

        return CategoryScore(
            category="structured_data_quality",
            raw_score=round(max(0.0, pts), 2),
            max_score=max_pts,
            data_completeness=1.0,
            deductions=deductions,
        )

    def _score_content_extractability(
        self, content: ContentExtractabilityRecord
    ) -> CategoryScore:
        max_pts = self.weights.content_extractability  # 25.0
        deductions: List[ScoreDeduction] = []
        if not content.extraction_succeeded:
            deductions.append(
                ScoreDeduction(
                    "content_extraction",
                    max_pts,
                    max_pts,
                    content.failure_reason or "Failed to extract main prose content.",
                )
            )
            return CategoryScore(
                category="content_extractability",
                raw_score=0.0,
                max_score=max_pts,
                data_completeness=0.25,
                deductions=deductions,
            )

        pts = 0.0
        observable_weight = 0.0

        # 1. Main-to-boilerplate ratio (6 pts)
        observable_weight += 6.0
        if content.main_to_boilerplate_ratio >= 0.35:
            pts += 6.0
        else:
            earned = round(6.0 * (content.main_to_boilerplate_ratio / 0.35), 2)
            pts += earned
            deductions.append(
                ScoreDeduction(
                    "main_to_boilerplate_ratio",
                    round(6.0 - earned, 2),
                    6.0,
                    f"Main content ratio {content.main_to_boilerplate_ratio:.2f} below 0.35 target.",
                )
            )

        # 2. Heading organization (6 pts)
        observable_weight += 6.0
        h_earned = round(6.0 * content.heading_organization_score, 2)
        pts += h_earned
        if h_earned < 6.0:
            deductions.append(
                ScoreDeduction(
                    "heading_organization",
                    round(6.0 - h_earned, 2),
                    6.0,
                    f"Heading organization score {content.heading_organization_score:.2f} (<1.0).",
                )
            )

        # 3. Answer completeness (7 pts)
        observable_weight += 7.0
        a_earned = round(7.0 * content.answer_completeness_score, 2)
        pts += a_earned
        if a_earned < 7.0:
            deductions.append(
                ScoreDeduction(
                    "answer_completeness",
                    round(7.0 - a_earned, 2),
                    7.0,
                    f"Answer completeness {content.answer_completeness_score:.2f} (word count={content.extracted_word_count}).",
                )
            )

        # 4. Information clarity + readability (6 pts)
        clarity_pts = round(3.0 * content.information_clarity_score, 2)
        pts += clarity_pts
        observable_weight += 3.0
        if clarity_pts < 3.0:
            deductions.append(
                ScoreDeduction(
                    "information_clarity",
                    round(3.0 - clarity_pts, 2),
                    3.0,
                    f"Information clarity index {content.information_clarity_score:.2f}.",
                )
            )

        if content.readability_flesch_ease is not None:
            observable_weight += 3.0
            # Optimal technical/web prose readability between 35 and 80
            if 35.0 <= content.readability_flesch_ease <= 85.0:
                pts += 3.0
            else:
                pts += 1.5
                deductions.append(
                    ScoreDeduction(
                        "readability",
                        1.5,
                        3.0,
                        f"Flesch reading ease {content.readability_flesch_ease} outside optimal 35-85 window.",
                    )
                )
        else:
            # Missing-data policy: scale remaining observed weight proportionally
            if observable_weight > 0:
                pts = pts * (max_pts / observable_weight)

        completeness = round(observable_weight / max_pts, 4)
        return CategoryScore(
            category="content_extractability",
            raw_score=round(min(max_pts, pts), 2),
            max_score=max_pts,
            data_completeness=completeness,
            deductions=deductions,
        )

    def _score_information_citation(
        self, content: ContentExtractabilityRecord
    ) -> CategoryScore:
        max_pts = self.weights.information_citation_quality  # 15.0
        deductions: List[ScoreDeduction] = []
        if not content.extraction_succeeded:
            return CategoryScore(
                category="information_citation_quality",
                raw_score=0.0,
                max_score=max_pts,
                data_completeness=0.0,
                deductions=[
                    ScoreDeduction("citation_quality", max_pts, max_pts, "No extracted text to evaluate.")
                ],
            )

        pts = 0.0
        # Entity density (4 pts)
        ent_pts = min(4.0, round(content.entity_count / 5.0 * 4.0, 2))
        pts += ent_pts
        if ent_pts < 4.0:
            deductions.append(
                ScoreDeduction(
                    "entity_clarity",
                    round(4.0 - ent_pts, 2),
                    4.0,
                    f"Detected {content.entity_count} named entities/acronyms (target >=5).",
                )
            )

        # Factual claim signals (4 pts)
        claim_pts = min(4.0, round(content.factual_claim_count / 3.0 * 4.0, 2))
        pts += claim_pts
        if claim_pts < 4.0:
            deductions.append(
                ScoreDeduction(
                    "factual_claims",
                    round(4.0 - claim_pts, 2),
                    4.0,
                    f"Detected {content.factual_claim_count} quantitative/dated factual claims (target >=3).",
                )
            )

        # External references / citations (4 pts)
        ref_pts = min(4.0, round(content.external_citation_count / 2.0 * 4.0, 2))
        pts += ref_pts
        if ref_pts < 4.0:
            deductions.append(
                ScoreDeduction(
                    "external_citations",
                    round(4.0 - ref_pts, 2),
                    4.0,
                    f"Found {content.external_citation_count} external reference links (target >=2).",
                )
            )

        # Author / date attribution (3 pts)
        if content.source_attribution_present:
            pts += 3.0
        else:
            deductions.append(
                ScoreDeduction(
                    "source_attribution",
                    3.0,
                    3.0,
                    "No author, publication date meta, <time>, or Article schema attribution detected.",
                )
            )

        return CategoryScore(
            category="information_citation_quality",
            raw_score=round(min(max_pts, pts), 2),
            max_score=max_pts,
            data_completeness=1.0,
            deductions=deductions,
        )

    def _score_ai_crawler_policy(
        self, crawl: PageCrawlRecord, tech: TechnicalAuditRecord
    ) -> CategoryScore:
        max_pts = self.weights.ai_crawler_policy  # 15.0
        deductions: List[ScoreDeduction] = []
        pts = 0.0

        # 1. robots.txt available & explicit (3 pts)
        if tech.robots_txt_available:
            pts += 3.0
        else:
            deductions.append(
                ScoreDeduction(
                    "robots_txt_presence",
                    3.0,
                    3.0,
                    "robots.txt was unavailable or returned non-200 status.",
                )
            )

        # 2. AI user-agent permissions across 6 bots (9 pts)
        if tech.ai_crawler_policies:
            per_bot = 9.0 / len(tech.ai_crawler_policies)
            disallowed_bots = []
            for pol in tech.ai_crawler_policies:
                if pol.robots_directive in {PolicyDirective.ALLOWED, PolicyDirective.UNSPECIFIED}:
                    pts += per_bot
                elif pol.robots_directive == PolicyDirective.ROBOTS_UNAVAILABLE:
                    pts += per_bot * 0.5
                else:
                    disallowed_bots.append(pol.user_agent)

            if disallowed_bots:
                loss = round(len(disallowed_bots) * per_bot, 2)
                deductions.append(
                    ScoreDeduction(
                        "ai_bot_restrictions",
                        loss,
                        9.0,
                        f"Disallowed in robots.txt: {', '.join(disallowed_bots)}.",
                    )
                )

        # 3. llms.txt presence (3 pts)
        if tech.llms_txt_available:
            pts += 3.0
        else:
            deductions.append(
                ScoreDeduction(
                    "llms_txt_presence",
                    3.0,
                    3.0,
                    "No /llms.txt machine-readable site guide detected at domain root.",
                )
            )

        return CategoryScore(
            category="ai_crawler_policy",
            raw_score=round(min(max_pts, pts), 2),
            max_score=max_pts,
            data_completeness=1.0,
            deductions=deductions,
        )


def aggregate_website_score(page_reports: List[ReadinessScoreReport]) -> tuple[Optional[float], float]:
    """Compute site-level mean readiness score over available pages only."""
    available = [r for r in page_reports if r.is_available and r.overall_score is not None]
    if not available:
        return None, 0.0
    mean_score = round(sum(r.overall_score for r in available if r.overall_score is not None) / len(available), 2)
    mean_conf = round(sum(r.confidence_index for r in available) / len(available), 4)
    return mean_score, mean_conf
