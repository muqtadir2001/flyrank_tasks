"""Module 3: Content Extractability and NLP Analysis Engine.

Every metric has an explicit, documented formula and never relies on keyword density alone.
"""

from __future__ import annotations

import math
import re
import urllib.parse
from collections import Counter
from html.parser import HTMLParser
from typing import Dict, List, Optional, Set, Tuple

from app.core.schemas import ContentExtractabilityRecord, TechnicalAuditRecord


STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were", "will",
    "with", "this", "these", "those", "or", "not", "can", "but", "if", "we", "you",
    "your", "our", "they", "their", "which", "who", "what", "when", "where", "how",
}

HEDGING_WORDS: Set[str] = {
    "maybe", "perhaps", "possibly", "arguably", "seemingly", "somewhat",
    "basically", "actually", "literally", "kind of", "sort of", "probably",
}


class _MainContentExtractor(HTMLParser):
    """Separates structural main content blocks from navigation/boilerplate regions."""

    BOILERPLATE_TAGS = {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside"}
    BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th", "blockquote", "pre"}

    def __init__(self, target_domain: str) -> None:
        super().__init__(convert_charrefs=True)
        self.target_domain = target_domain
        self._skip_depth = 0
        self._in_main_or_article = 0
        self._current_block_tag: Optional[str] = None
        self._current_block_text: List[str] = []

        self.all_visible_words = 0
        self.main_paragraphs: List[str] = []
        self.headings: List[Tuple[int, str]] = []
        self.list_item_count = 0
        self.table_count = 0
        self.external_citations: Set[str] = set()
        self.has_author_or_date_meta = False
        self.has_time_tag = False

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag_l in self.BOILERPLATE_TAGS:
            self._skip_depth += 1
            return

        if tag_l in {"main", "article"}:
            self._in_main_or_article += 1
        elif tag_l == "table" and self._skip_depth == 0:
            self.table_count += 1
        elif tag_l == "time" and self._skip_depth == 0:
            self.has_time_tag = True
        elif tag_l == "meta":
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            if name in {"author", "date", "dc.date", "article:published_time"} or prop in {
                "article:published_time",
                "article:author",
            }:
                if attr_map.get("content", "").strip():
                    self.has_author_or_date_meta = True

        if self._skip_depth == 0 and tag_l == "a" and attr_map.get("href"):
            href = attr_map["href"].strip()
            if href.startswith(("http://", "https://")):
                netloc = urllib.parse.urlsplit(href).netloc.lower()
                if netloc and netloc != self.target_domain:
                    self.external_citations.add(href)

        if self._skip_depth == 0 and tag_l in self.BLOCK_TAGS:
            self._current_block_tag = tag_l
            self._current_block_text = []

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in self.BOILERPLATE_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag_l in {"main", "article"} and self._in_main_or_article > 0:
            self._in_main_or_article -= 1

        if tag_l == self._current_block_tag:
            text = " ".join("".join(self._current_block_text).split()).strip()
            if text:
                if tag_l.startswith("h") and len(tag_l) == 2 and tag_l[1].isdigit():
                    self.headings.append((int(tag_l[1]), text))
                elif tag_l == "li":
                    self.list_item_count += 1
                    if len(text.split()) >= 4:
                        self.main_paragraphs.append(text)
                elif len(text.split()) >= 5:
                    self.main_paragraphs.append(text)
            self._current_block_tag = None
            self._current_block_text = []

    def handle_data(self, data: str) -> None:
        words = data.split()
        if not words:
            return
        # Track total HTML visible text outside script/style
        if self._skip_depth == 0:
            self.all_visible_words += len(words)
            if self._current_block_tag is not None:
                self._current_block_text.append(data)
        elif self._skip_depth > 0:
            # Count boilerplate words in nav/header/footer (excluding script/style)
            pass


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def compute_flesch_reading_ease(text: str) -> Optional[float]:
    """Flesch Reading Ease: 206.835 - 1.015*(words/sentences) - 84.6*(syllables/words)."""
    words = re.findall(r"[A-Za-z0-9'-]+", text)
    if len(words) < 30:
        return None
    sentences = [s for s in re.split(r"[.!?]+", text) if len(s.strip().split()) >= 2]
    sentence_count = max(1, len(sentences))
    syllables = sum(_count_syllables(w) for w in words)
    asl = len(words) / sentence_count
    asw = syllables / len(words)
    score = 206.835 - (1.015 * asl) - (84.6 * asw)
    return round(max(0.0, min(100.0, score)), 2)


def _tfidf_cosine_adjacent(paragraphs: List[str]) -> Optional[float]:
    """Computes average TF-IDF cosine similarity across adjacent paragraphs as semantic coherence."""
    if len(paragraphs) < 2:
        return None
    docs = [
        [t for t in re.findall(r"[a-z]{3,}", p.lower()) if t not in STOPWORDS]
        for p in paragraphs
    ]
    docs = [d for d in docs if len(d) >= 3]
    if len(docs) < 2:
        return None

    n_docs = len(docs)
    df: Counter[str] = Counter()
    for d in docs:
        for term in set(d):
            df[term] += 1

    vectors: List[Dict[str, float]] = []
    for d in docs:
        tf = Counter(d)
        vec: Dict[str, float] = {}
        for term, cnt in tf.items():
            idf = math.log((1 + n_docs) / (1 + df[term])) + 1.0
            vec[term] = (cnt / len(d)) * idf
        vectors.append(vec)

    sims: List[float] = []
    for i in range(len(vectors) - 1):
        v1, v2 = vectors[i], vectors[i + 1]
        dot = sum(v1[k] * v2.get(k, 0.0) for k in v1)
        norm1 = math.sqrt(sum(val * val for val in v1.values()))
        norm2 = math.sqrt(sum(val * val for val in v2.values()))
        if norm1 > 0 and norm2 > 0:
            sims.append(dot / (norm1 * norm2))
    if not sims:
        return None
    return round(sum(sims) / len(sims), 4)


class ContentExtractabilityAnalyzer:
    """Computes documented NLP & structural extractability metrics from HTML."""

    ENTITY_PATTERN = re.compile(r"\b(?:[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})*|[A-Z]{2,6})\b")
    FACTUAL_CLAIM_PATTERN = re.compile(
        r"\b(?:\d+(?:\.\d+)?%|\d{4}\b|\$\d+|\d+(?:\.\d+)?\s*(?:ms|s|kg|km|mb|gb|million|billion|users|pages|studies|percent))\b",
        re.IGNORECASE,
    )
    DEFINITIONAL_PATTERN = re.compile(
        r"\b(?:is defined as|refers to|means|consists of|provides|measures|according to|in summary)\b",
        re.IGNORECASE,
    )

    def analyze(
        self,
        page_url: str,
        domain: str,
        html: Optional[str],
        tech_audit: TechnicalAuditRecord,
    ) -> ContentExtractabilityRecord:
        if html is None:
            return ContentExtractabilityRecord(
                page_url=page_url,
                extraction_succeeded=False,
                failure_reason="HTML unavailable (page not fetched)",
            )

        extractor = _MainContentExtractor(target_domain=domain)
        try:
            extractor.feed(html)
        except Exception as exc:
            return ContentExtractabilityRecord(
                page_url=page_url,
                extraction_succeeded=False,
                failure_reason=f"HTML parse failure: {exc}",
            )

        main_text = "\n".join(extractor.main_paragraphs).strip()
        extracted_words = main_text.split()
        extracted_word_count = len(extracted_words)

        # Estimate boilerplate ratio against total tag-stripped text
        raw_text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL | re.IGNORECASE)
        raw_text = re.sub(r"<[^>]+>", " ", raw_text)
        total_html_words = max(1, len(raw_text.split()))
        main_ratio = round(min(1.0, extracted_word_count / total_html_words), 4)

        readability = compute_flesch_reading_ease(main_text)

        # Heading organization score (0..1): H1 present, valid hierarchy, >=2 subheadings, descriptive text
        heading_score = 0.0
        if tech_audit.heading_counts.get("h1", 0) == 1:
            heading_score += 0.35
        if tech_audit.heading_hierarchy_valid:
            heading_score += 0.35
        if len(extractor.headings) >= 3:
            heading_score += 0.20
        avg_heading_words = (
            sum(len(h_text.split()) for _, h_text in extractor.headings) / len(extractor.headings)
            if extractor.headings
            else 0.0
        )
        if 2.0 <= avg_heading_words <= 10.0:
            heading_score += 0.10
        heading_score = round(min(1.0, heading_score), 4)

        # Answer completeness score (0..1): word depth + structured lists/tables + definitional clarity
        completeness = 0.0
        if extracted_word_count >= 150:
            completeness += min(0.45, 0.15 + 0.30 * min(1.0, extracted_word_count / 600.0))
        elif extracted_word_count >= 50:
            completeness += 0.12
        if extractor.list_item_count >= 3 or extractor.table_count >= 1:
            completeness += 0.25
        definitional_hits = len(self.DEFINITIONAL_PATTERN.findall(main_text))
        if definitional_hits >= 1:
            completeness += min(0.30, 0.15 * definitional_hits)
        completeness = round(min(1.0, completeness), 4)

        # Information clarity score (0..1): optimal avg sentence length (12-22 words) - hedging density
        sentences = [s.strip() for s in re.split(r"[.!?]+", main_text) if len(s.strip().split()) >= 3]
        if sentences:
            avg_sent_len = sum(len(s.split()) for s in sentences) / len(sentences)
            if 10.0 <= avg_sent_len <= 24.0:
                len_component = 0.75
            elif avg_sent_len < 10.0:
                len_component = 0.55
            else:
                len_component = max(0.25, 0.75 - 0.02 * (avg_sent_len - 24.0))

            lower_text = main_text.lower()
            hedge_hits = sum(lower_text.count(h) for h in HEDGING_WORDS)
            hedge_penalty = min(0.25, hedge_hits / max(1, len(sentences)) * 0.25)
            clarity_score = round(max(0.0, min(1.0, len_component + 0.25 - hedge_penalty)), 4)
        else:
            clarity_score = 0.0

        # Entities & factual claims
        entities = set(self.ENTITY_PATTERN.findall(main_text))
        factual_claims = self.FACTUAL_CLAIM_PATTERN.findall(main_text)

        # Source attribution via meta author/date, <time>, or JSON-LD author/date hints
        has_schema_attribution = any(
            st in {"Article", "NewsArticle", "BlogPosting", "ScholarlyArticle", "TechArticle"}
            for st in tech_audit.schema_types
        )
        source_attribution = (
            extractor.has_author_or_date_meta or extractor.has_time_tag or has_schema_attribution
        )

        semantic_coherence = _tfidf_cosine_adjacent(extractor.main_paragraphs)

        return ContentExtractabilityRecord(
            page_url=page_url,
            extraction_succeeded=extracted_word_count > 0,
            extracted_word_count=extracted_word_count,
            main_to_boilerplate_ratio=main_ratio,
            readability_flesch_ease=readability,
            heading_organization_score=heading_score,
            answer_completeness_score=completeness,
            information_clarity_score=clarity_score,
            entity_count=len(entities),
            factual_claim_count=len(factual_claims),
            external_citation_count=len(extractor.external_citations),
            source_attribution_present=source_attribution,
            semantic_coherence_score=semantic_coherence,
            failure_reason=None if extracted_word_count > 0 else "No extractable prose blocks found",
        )
