"""Module 2: Technical Website and AI Crawler Policy Auditor."""

from __future__ import annotations

import json
import urllib.parse
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from app.core.schemas import (
    CrawlerPolicyResult,
    PageCrawlRecord,
    PolicyDirective,
    TechnicalAuditRecord,
)
from app.crawler.crawler import RobotsRulesEngine, normalize_url


class _TechnicalHTMLParser(HTMLParser):
    """Extracts SEO/GEO technical tags, headings, images, internal links, and JSON-LD."""

    def __init__(self, page_url: str, target_domain: str) -> None:
        super().__init__(convert_charrefs=True)
        self.page_url = page_url
        self.target_domain = target_domain

        self._in_title = False
        self._title_parts: List[str] = []
        self._current_heading: Optional[str] = None
        self._heading_order: List[int] = []
        self._in_json_ld = False
        self._json_ld_parts: List[str] = []

        self.meta_description: Optional[str] = None
        self.canonical_url: Optional[str] = None
        self.robots_meta_directives: List[str] = []
        self.heading_counts: Dict[str, int] = {f"h{i}": 0 for i in range(1, 7)}
        self.internal_links: set[str] = set()
        self.image_count = 0
        self.images_with_alt_count = 0
        self.json_ld_raw_blocks: List[str] = []

    @property
    def title(self) -> Optional[str]:
        txt = " ".join("".join(self._title_parts).split()).strip()
        return txt if txt else None

    @property
    def heading_hierarchy_valid(self) -> bool:
        if not self._heading_order:
            return False
        if self.heading_counts["h1"] != 1:
            return False
        prev = self._heading_order[0]
        if prev != 1:
            return False
        for level in self._heading_order[1:]:
            if level > prev + 1:
                return False
            prev = level
        return True

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag_l == "title":
            self._in_title = True
        elif tag_l in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._current_heading = tag_l
            self.heading_counts[tag_l] += 1
            self._heading_order.append(int(tag_l[1]))
        elif tag_l == "meta":
            name = attr_map.get("name", "").lower()
            content = attr_map.get("content", "").strip()
            if name == "description" and content and self.meta_description is None:
                self.meta_description = content
            elif name in {"robots", "googlebot", "gptbot", "claudebot"} and content:
                self.robots_meta_directives.append(f"{name}:{content.lower()}")
        elif tag_l == "link":
            rel_tokens = attr_map.get("rel", "").lower().split()
            if "canonical" in rel_tokens and attr_map.get("href"):
                self.canonical_url = normalize_url(attr_map["href"], self.page_url) or attr_map["href"].strip()
        elif tag_l == "a" and attr_map.get("href"):
            norm = normalize_url(attr_map["href"], self.page_url)
            if norm and urllib.parse.urlsplit(norm).netloc == self.target_domain:
                self.internal_links.add(norm)
        elif tag_l == "img":
            self.image_count += 1
            if attr_map.get("alt", "").strip():
                self.images_with_alt_count += 1
        elif tag_l == "script":
            script_type = attr_map.get("type", "").lower()
            if "ld+json" in script_type:
                self._in_json_ld = True
                self._json_ld_parts = []

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "title":
            self._in_title = False
        elif tag_l == self._current_heading:
            self._current_heading = None
        elif tag_l == "script" and self._in_json_ld:
            self._in_json_ld = False
            raw_json = "".join(self._json_ld_parts).strip()
            if raw_json:
                self.json_ld_raw_blocks.append(raw_json)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        elif self._in_json_ld:
            self._json_ld_parts.append(data)


def _extract_schema_types(obj: Any, found: List[str]) -> None:
    if isinstance(obj, dict):
        t = obj.get("@type")
        if isinstance(t, str) and t.strip():
            found.append(t.strip())
        elif isinstance(t, list):
            for item in t:
                if isinstance(item, str) and item.strip():
                    found.append(item.strip())
        for val in obj.values():
            _extract_schema_types(val, found)
    elif isinstance(obj, list):
        for item in obj:
            _extract_schema_types(item, found)


class TechnicalAuditor:
    """Evaluates HTML technical signals, JSON-LD validity, and 6 AI crawler policies."""

    def __init__(self, ai_crawler_agents: List[str]) -> None:
        self.ai_crawler_agents = ai_crawler_agents

    def audit_page(
        self,
        crawl_record: PageCrawlRecord,
        html: Optional[str],
        headers: Dict[str, str],
        site_meta: Dict[str, Any],
    ) -> TechnicalAuditRecord:
        robots_engine: Optional[RobotsRulesEngine] = site_meta.get("robots_engine")
        robots_available = bool(site_meta.get("robots_available", False))
        sitemap_available = bool(site_meta.get("sitemap_available", False))
        llms_available = bool(site_meta.get("llms_txt_available", False))

        parsed_url = urllib.parse.urlsplit(crawl_record.final_url or crawl_record.url)
        url_path = parsed_url.path or "/"
        if parsed_url.query:
            url_path = f"{url_path}?{parsed_url.query}"

        policies: List[CrawlerPolicyResult] = []
        for agent in self.ai_crawler_agents:
            if not robots_available or robots_engine is None:
                policies.append(
                    CrawlerPolicyResult(
                        user_agent=agent,
                        robots_directive=PolicyDirective.ROBOTS_UNAVAILABLE,
                        matched_rule=None,
                    )
                )
            else:
                directive_str, matched_rule = robots_engine.evaluate(agent, url_path)
                directive_enum = {
                    "allowed": PolicyDirective.ALLOWED,
                    "disallowed": PolicyDirective.DISALLOWED,
                    "unspecified": PolicyDirective.UNSPECIFIED,
                }.get(directive_str, PolicyDirective.UNSPECIFIED)
                policies.append(
                    CrawlerPolicyResult(
                        user_agent=agent,
                        robots_directive=directive_enum,
                        matched_rule=matched_rule,
                    )
                )

        if html is None:
            return TechnicalAuditRecord(
                page_url=crawl_record.url,
                http_status_code=crawl_record.http_status_code,
                sitemap_available=sitemap_available,
                robots_txt_available=robots_available,
                llms_txt_available=llms_available,
                ai_crawler_policies=policies,
            )

        parser = _TechnicalHTMLParser(
            page_url=crawl_record.final_url or crawl_record.url,
            target_domain=crawl_record.domain,
        )
        try:
            parser.feed(html)
        except Exception:
            pass

        x_robots = headers.get("x-robots-tag", "").strip().lower()
        if x_robots:
            parser.robots_meta_directives.append(f"x-robots-tag:{x_robots}")

        json_ld_valid_count = 0
        schema_types: List[str] = []
        for block in parser.json_ld_raw_blocks:
            try:
                parsed_json = json.loads(block)
                json_ld_valid_count += 1
                _extract_schema_types(parsed_json, schema_types)
            except (json.JSONDecodeError, TypeError):
                continue

        # Preserve order while deduplicating schema types
        unique_schema_types = list(dict.fromkeys(schema_types))

        title = parser.title
        meta_desc = parser.meta_description

        return TechnicalAuditRecord(
            page_url=crawl_record.url,
            http_status_code=crawl_record.http_status_code,
            title=title,
            title_length=len(title) if title else 0,
            meta_description=meta_desc,
            meta_description_length=len(meta_desc) if meta_desc else 0,
            canonical_url=parser.canonical_url,
            robots_meta_directives=parser.robots_meta_directives,
            heading_counts=parser.heading_counts,
            heading_hierarchy_valid=parser.heading_hierarchy_valid,
            internal_link_count=len(parser.internal_links),
            image_count=parser.image_count,
            images_with_alt_count=parser.images_with_alt_count,
            json_ld_blocks_found=len(parser.json_ld_raw_blocks),
            json_ld_valid_count=json_ld_valid_count,
            schema_types=unique_schema_types,
            sitemap_available=sitemap_available,
            robots_txt_available=robots_available,
            llms_txt_available=llms_available,
            ai_crawler_policies=policies,
        )
