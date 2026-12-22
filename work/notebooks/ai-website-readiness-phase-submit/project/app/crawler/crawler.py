"""Module 1: Polite, policy-aware multi-page website crawler."""

from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Callable, Dict, List, Optional, Set, Tuple

from app.config import CrawlerConfig
from app.core.logging_config import configure_logging
from app.core.schemas import CrawlStatus, DiscoverySource, PageCrawlRecord


logger = configure_logging(logger_name="ai_readiness.crawler")


@dataclass
class CrawledPageArtifact:
    record: PageCrawlRecord
    html: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)


class _LinkAndMetaParser(HTMLParser):
    """Lightweight HTML parser to discover links, canonical URLs, and meta robots."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: List[str] = []
        self.canonical_url: Optional[str] = None
        self.meta_robots: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        tag_l = tag.lower()
        if tag_l == "a" and "href" in attr_map:
            href = attr_map["href"].strip()
            if href:
                self.links.append(href)
        elif tag_l == "link":
            rel = attr_map.get("rel", "").lower().split()
            if "canonical" in rel and attr_map.get("href"):
                self.canonical_url = attr_map["href"].strip()
        elif tag_l == "meta":
            name = attr_map.get("name", "").lower()
            if name in {"robots", "googlebot", "gptbot", "claudebot"} and attr_map.get("content"):
                self.meta_robots.append(attr_map["content"].strip().lower())


def normalize_url(raw_url: str, base_url: Optional[str] = None) -> Optional[str]:
    """Resolve relative links, strip fragments, normalize scheme/host, and ignore non-HTTP(S)."""
    candidate = raw_url.strip()
    if not candidate or candidate.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    if base_url:
        candidate = urllib.parse.urljoin(base_url, candidate)

    parsed = urllib.parse.urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None

    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if (scheme == "http" and netloc.endswith(":80")) or (
        scheme == "https" and netloc.endswith(":443")
    ):
        netloc = netloc.rsplit(":", 1)[0]

    path = parsed.path or "/"

    return urllib.parse.urlunsplit((scheme, netloc, path, parsed.query, ""))


class RobotsRulesEngine:
    """Deterministic longest-match robots.txt parser supporting AI user-agent evaluation."""

    def __init__(self, robots_txt: Optional[str] = None) -> None:
        self.raw_text = robots_txt or ""
        self.sitemaps: List[str] = []
        self._groups: Dict[str, List[Tuple[str, str]]] = {}
        if robots_txt is not None:
            self._parse(robots_txt)

    def _parse(self, text: str) -> None:
        current_agents: List[str] = []
        last_was_directive = False

        for raw_line in text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            key, val = line.split(":", 1)
            directive = key.strip().lower()
            value = val.strip()

            if directive == "sitemap":
                if value:
                    self.sitemaps.append(value)
                continue

            if directive == "user-agent":
                if last_was_directive:
                    current_agents = []
                    last_was_directive = False
                agent = value.lower()
                if agent:
                    current_agents.append(agent)
                    self._groups.setdefault(agent, [])
            elif directive in {"allow", "disallow"}:
                last_was_directive = True
                if not current_agents:
                    continue
                for agent in current_agents:
                    self._groups.setdefault(agent, []).append((directive, value))

    def evaluate(self, user_agent: str, url_path: str) -> Tuple[str, Optional[str]]:
        """Return (allowed|disallowed|unspecified, matched_rule)."""
        if not self.raw_text.strip():
            return "unspecified", None

        ua_lower = user_agent.lower()
        rules: List[Tuple[str, str]] = []
        matched_group = None

        # Exact/prefix agent match before wildcard fallback
        for group_agent in self._groups:
            if group_agent != "*" and group_agent in ua_lower:
                rules = self._groups[group_agent]
                matched_group = group_agent
                break

        if not rules and "*" in self._groups:
            rules = self._groups["*"]
            matched_group = "*"

        if not rules:
            return "unspecified", None

        best_len = -1
        best_directive = "allowed"
        best_rule: Optional[str] = None

        for directive, pattern in rules:
            if directive == "disallow" and pattern == "":
                continue
            if self._matches_pattern(url_path, pattern):
                pat_len = len(pattern)
                # RFC 9309: Allow wins ties of equal path length
                if pat_len > best_len or (pat_len == best_len and directive == "allow"):
                    best_len = pat_len
                    best_directive = "allowed" if directive == "allow" else "disallowed"
                    best_rule = f"User-agent: {matched_group} | {directive.title()}: {pattern}"

        if best_len == -1:
            return "allowed", f"User-agent: {matched_group} (no disallow match)"
        return best_directive, best_rule

    def is_allowed(self, user_agent: str, url_path: str) -> bool:
        status, _ = self.evaluate(user_agent, url_path)
        return status != "disallowed"

    @staticmethod
    def _matches_pattern(path: str, pattern: str) -> bool:
        if not pattern:
            return False
        anchored_end = pattern.endswith("$")
        core = pattern[:-1] if anchored_end else pattern
        parts = core.split("*")
        pos = 0
        for idx, part in enumerate(parts):
            if not part:
                continue
            found = path.find(part, pos)
            if idx == 0 and not core.startswith("*") and found != 0:
                return False
            if found == -1:
                return False
            pos = found + len(part)
        if anchored_end and pos != len(path):
            return False
        return True


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Records HTTP redirects explicitly rather than hiding them."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class MultiPageCrawler:
    """Bounded, robots-respecting multi-page crawler with explicit status classification."""

    def __init__(self, config: CrawlerConfig) -> None:
        self.config = config
        self._last_request_ts: float = 0.0

    def _polite_sleep(self) -> None:
        if self.config.request_delay_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_request_ts
        if self._last_request_ts > 0 and elapsed < self.config.request_delay_seconds:
            time.sleep(self.config.request_delay_seconds - elapsed)

    def fetch_url(
        self, url: str, user_agent: Optional[str] = None, max_redirects: int = 5
    ) -> Tuple[Optional[int], str, List[str], Dict[str, str], Optional[bytes], Optional[str], float]:
        """Fetch a single URL with retries, timeout, and explicit redirect chain tracking."""
        current_url = url
        redirect_chain: List[str] = []
        headers_out: Dict[str, str] = {}
        ua = user_agent or self.config.user_agent
        opener = urllib.request.build_opener(_NoRedirectHandler())
        start = time.monotonic()

        for _ in range(max_redirects + 1):
            attempt = 0
            while attempt <= self.config.max_retries:
                self._polite_sleep()
                self._last_request_ts = time.monotonic()
                req = urllib.request.Request(
                    current_url,
                    headers={
                        "User-Agent": ua,
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    },
                )
                try:
                    with opener.open(req, timeout=self.config.timeout_seconds) as resp:
                        body = resp.read(2_500_000)  # 2.5 MB safety cap
                        headers_out = {k.lower(): v for k, v in resp.headers.items()}
                        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return resp.status, current_url, redirect_chain, headers_out, body, None, elapsed_ms
                except urllib.error.HTTPError as exc:
                    headers_out = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
                    if exc.code in {301, 302, 303, 307, 308} and "location" in headers_out:
                        joined = urllib.parse.urljoin(current_url, headers_out["location"].strip())
                        parsed_next = urllib.parse.urlsplit(joined)
                        next_url = (
                            urllib.parse.urlunsplit((
                                parsed_next.scheme.lower(),
                                parsed_next.netloc.lower(),
                                parsed_next.path or "/",
                                parsed_next.query,
                                "",
                            ))
                            if parsed_next.scheme.lower() in {"http", "https"} and parsed_next.netloc
                            else None
                        )
                        if next_url and next_url not in redirect_chain and next_url != current_url:
                            redirect_chain.append(current_url)
                            current_url = next_url
                            break
                        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return exc.code, current_url, redirect_chain, headers_out, None, "Redirect loop or invalid Location", elapsed_ms
                    # Never bypass 401/403 authentication or access controls
                    if exc.code in {401, 403, 404, 410, 451} or attempt >= self.config.max_retries:
                        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return exc.code, current_url, redirect_chain, headers_out, None, f"HTTP {exc.code}: {exc.reason}", elapsed_ms
                    attempt += 1
                    time.sleep(0.4 * attempt)
                except TimeoutError:
                    if attempt >= self.config.max_retries:
                        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return None, current_url, redirect_chain, headers_out, None, "Request timed out", elapsed_ms
                    attempt += 1
                except urllib.error.URLError as exc:
                    reason_str = str(exc.reason)
                    if "timed out" in reason_str.lower() and attempt >= self.config.max_retries:
                        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return None, current_url, redirect_chain, headers_out, None, f"Timeout: {reason_str}", elapsed_ms
                    if attempt >= self.config.max_retries:
                        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                        return None, current_url, redirect_chain, headers_out, None, f"Connection error: {reason_str}", elapsed_ms
                    attempt += 1
                    time.sleep(0.4 * attempt)
                except Exception as exc:  # noqa: BLE001
                    elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
                    return None, current_url, redirect_chain, headers_out, None, f"Fetch error: {exc}", elapsed_ms
            else:
                break

        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
        return None, current_url, redirect_chain, headers_out, None, "Exceeded maximum redirects", elapsed_ms

    def fetch_robots_and_sitemaps(
        self, base_origin: str, target_domain: str
    ) -> Tuple[Optional[str], RobotsRulesEngine, List[str], bool]:
        """Fetch robots.txt, parse sitemap directives, and discover initial sitemap URLs."""
        robots_url = f"{base_origin}/robots.txt"
        status, _, _, _, body, _, _ = self.fetch_url(robots_url)
        robots_txt: Optional[str] = None
        robots_available = False
        if status == 200 and body is not None:
            robots_txt = body.decode("utf-8", errors="replace")
            robots_available = True

        engine = RobotsRulesEngine(robots_txt)
        sitemap_candidates = list(engine.sitemaps) or [f"{base_origin}/sitemap.xml"]
        discovered_from_sitemap: List[str] = []
        sitemap_available = False

        for sm_url in sitemap_candidates[:3]:
            norm_sm = normalize_url(sm_url)
            if not norm_sm:
                continue
            sm_status, _, _, _, sm_body, _, _ = self.fetch_url(norm_sm)
            if sm_status == 200 and sm_body:
                urls = self._parse_sitemap_xml(sm_body.decode("utf-8", errors="replace"), target_domain)
                if urls:
                    sitemap_available = True
                    discovered_from_sitemap.extend(urls)

        # Deduplicate preserving order
        seen: Set[str] = set()
        unique_urls: List[str] = []
        for u in discovered_from_sitemap:
            if u not in seen:
                seen.add(u)
                unique_urls.append(u)

        return robots_txt, engine, unique_urls, sitemap_available or bool(unique_urls), robots_available  # type: ignore[return-value]

    def _parse_sitemap_xml(self, xml_text: str, target_domain: str, depth: int = 0) -> List[str]:
        urls: List[str] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return urls

        tag_name = root.tag.lower()
        if tag_name.endswith("sitemapindex") and depth < 1:
            for loc in root.findall(".//{*}loc"):
                if loc.text:
                    sub_url = normalize_url(loc.text)
                    if sub_url and len(urls) < self.config.max_pages:
                        st, _, _, _, body, _, _ = self.fetch_url(sub_url)
                        if st == 200 and body:
                            urls.extend(
                                self._parse_sitemap_xml(
                                    body.decode("utf-8", errors="replace"), target_domain, depth + 1
                                )
                            )
        else:
            for loc in root.findall(".//{*}loc"):
                if loc.text:
                    norm = normalize_url(loc.text)
                    if norm and urllib.parse.urlsplit(norm).netloc == target_domain:
                        urls.append(norm)
        return urls

    def crawl(
        self,
        seed_url: str,
        progress_callback: Optional[Callable[[Dict[str, object]], None]] = None,
    ) -> Tuple[List[CrawledPageArtifact], Dict[str, object]]:
        """Execute bounded BFS crawl starting from seed_url plus sitemap discovery."""
        normalized_seed = normalize_url(seed_url)
        if not normalized_seed:
            raise ValueError(f"Invalid seed URL: {seed_url}")

        parsed_seed = urllib.parse.urlsplit(normalized_seed)
        target_domain = parsed_seed.netloc
        base_origin = f"{parsed_seed.scheme}://{target_domain}"

        robots_txt, robots_engine, sitemap_urls, sitemap_available, robots_available = (
            self._fetch_site_policies(base_origin, target_domain)
        )

        # Check llms.txt availability once per domain
        llms_status, _, _, _, _, _, _ = self.fetch_url(f"{base_origin}/llms.txt")
        llms_txt_available = llms_status == 200

        queue: deque[Tuple[str, int, DiscoverySource]] = deque()
        queued_or_seen: Set[str] = set()

        queue.append((normalized_seed, 0, DiscoverySource.SEED))
        queued_or_seen.add(normalized_seed)

        for sm_url in sitemap_urls:
            if sm_url not in queued_or_seen and len(queued_or_seen) < self.config.max_pages * 3:
                queue.append((sm_url, 1, DiscoverySource.SITEMAP))
                queued_or_seen.add(sm_url)

        artifacts: List[CrawledPageArtifact] = []
        processed_count = 0

        while queue:
            url, depth, source = queue.popleft()

            if processed_count >= self.config.max_pages:
                artifacts.append(
                    CrawledPageArtifact(
                        record=PageCrawlRecord(
                            url=url,
                            normalized_url=url,
                            domain=target_domain,
                            depth=depth,
                            discovery_source=source,
                            status=CrawlStatus.FILTERED_DEPTH_OR_LIMIT,
                            failure_reason=f"Exceeded max_pages limit ({self.config.max_pages})",
                        )
                    )
                )
                continue

            if depth > self.config.max_depth:
                artifacts.append(
                    CrawledPageArtifact(
                        record=PageCrawlRecord(
                            url=url,
                            normalized_url=url,
                            domain=target_domain,
                            depth=depth,
                            discovery_source=source,
                            status=CrawlStatus.FILTERED_DEPTH_OR_LIMIT,
                            failure_reason=f"Exceeded max_depth ({self.config.max_depth})",
                        )
                    )
                )
                continue

            parsed_u = urllib.parse.urlsplit(url)
            url_path = parsed_u.path or "/"
            if parsed_u.query:
                url_path = f"{url_path}?{parsed_u.query}"

            if self.config.respect_robots_txt and not robots_engine.is_allowed(
                self.config.user_agent, url_path
            ):
                artifacts.append(
                    CrawledPageArtifact(
                        record=PageCrawlRecord(
                            url=url,
                            normalized_url=url,
                            domain=target_domain,
                            depth=depth,
                            discovery_source=source,
                            status=CrawlStatus.FILTERED_ROBOTS,
                            is_indexable=False,
                            failure_reason="Disallowed by robots.txt",
                        )
                    )
                )
                continue

            processed_count += 1
            http_status, final_url, redirects, headers, body, err_msg, elapsed_ms = self.fetch_url(url)

            if http_status is None:
                status_enum = (
                    CrawlStatus.FAILED_TIMEOUT
                    if err_msg and "time" in err_msg.lower()
                    else CrawlStatus.FAILED_CONNECTION
                )
                artifacts.append(
                    CrawledPageArtifact(
                        record=PageCrawlRecord(
                            url=url,
                            normalized_url=url,
                            domain=target_domain,
                            depth=depth,
                            discovery_source=source,
                            status=status_enum,
                            final_url=final_url,
                            redirect_chain=redirects,
                            failure_reason=err_msg,
                            response_time_ms=elapsed_ms,
                        ),
                        headers=headers,
                    )
                )
            elif http_status >= 400 or body is None:
                artifacts.append(
                    CrawledPageArtifact(
                        record=PageCrawlRecord(
                            url=url,
                            normalized_url=url,
                            domain=target_domain,
                            depth=depth,
                            discovery_source=source,
                            status=CrawlStatus.FAILED_HTTP,
                            http_status_code=http_status,
                            final_url=final_url,
                            redirect_chain=redirects,
                            content_type=headers.get("content-type"),
                            is_indexable=False,
                            failure_reason=err_msg or f"HTTP {http_status}",
                            response_time_ms=elapsed_ms,
                        ),
                        headers=headers,
                    )
                )
            else:
                content_type = headers.get("content-type", "")
                if content_type and ("html" not in content_type.lower() and "xhtml" not in content_type.lower()):
                    artifacts.append(
                        CrawledPageArtifact(
                            record=PageCrawlRecord(
                                url=url,
                                normalized_url=url,
                                domain=target_domain,
                                depth=depth,
                                discovery_source=source,
                                status=CrawlStatus.FILTERED_NON_HTML,
                                http_status_code=http_status,
                                final_url=final_url,
                                redirect_chain=redirects,
                                content_type=content_type,
                                failure_reason=f"Non-HTML content-type: {content_type}",
                                response_time_ms=elapsed_ms,
                            ),
                            headers=headers,
                        )
                    )
                else:
                    html_text = body.decode("utf-8", errors="replace")
                    parser = _LinkAndMetaParser()
                    try:
                        parser.feed(html_text)
                    except Exception:
                        pass

                    x_robots = headers.get("x-robots-tag", "").lower()
                    all_robots_directives = list(parser.meta_robots)
                    if x_robots:
                        all_robots_directives.append(x_robots)
                    noindex = any("noindex" in d or "none" in d for d in all_robots_directives)

                    artifacts.append(
                        CrawledPageArtifact(
                            record=PageCrawlRecord(
                                url=url,
                                normalized_url=url,
                                domain=target_domain,
                                depth=depth,
                                discovery_source=source,
                                status=CrawlStatus.SUCCESS,
                                http_status_code=http_status,
                                final_url=final_url,
                                redirect_chain=redirects,
                                content_type=content_type or "text/html",
                                is_indexable=not noindex,
                                response_time_ms=elapsed_ms,
                            ),
                            html=html_text,
                            headers=headers,
                        )
                    )

                    # Enqueue discovered internal links and canonical URL
                    if depth < self.config.max_depth:
                        if parser.canonical_url:
                            norm_canon = normalize_url(parser.canonical_url, final_url)
                            if (
                                norm_canon
                                and urllib.parse.urlsplit(norm_canon).netloc == target_domain
                                and norm_canon not in queued_or_seen
                            ):
                                queue.append((norm_canon, depth + 1, DiscoverySource.CANONICAL))
                                queued_or_seen.add(norm_canon)

                        for link in parser.links:
                            norm_link = normalize_url(link, final_url)
                            if (
                                norm_link
                                and urllib.parse.urlsplit(norm_link).netloc == target_domain
                                and norm_link not in queued_or_seen
                            ):
                                queue.append((norm_link, depth + 1, DiscoverySource.INTERNAL_LINK))
                                queued_or_seen.add(norm_link)

            if progress_callback:
                progress_callback(
                    {
                        "url": url,
                        "status": artifacts[-1].record.status.value,
                        "discovered": len(queued_or_seen),
                        "processed": processed_count,
                        "max_pages": self.config.max_pages,
                    }
                )

        site_meta = {
            "domain": target_domain,
            "base_origin": base_origin,
            "robots_txt": robots_txt,
            "robots_available": robots_available,
            "robots_engine": robots_engine,
            "sitemap_available": sitemap_available,
            "sitemap_urls_found": len(sitemap_urls),
            "llms_txt_available": llms_txt_available,
            "pages_discovered": len(queued_or_seen),
        }
        logger.info(
            "Crawl finished for %s: discovered=%d, processed=%d",
            target_domain,
            len(queued_or_seen),
            processed_count,
        )
        return artifacts, site_meta

    def _fetch_site_policies(
        self, base_origin: str, target_domain: str
    ) -> Tuple[Optional[str], RobotsRulesEngine, List[str], bool, bool]:
        robots_url = f"{base_origin}/robots.txt"
        status, _, _, _, body, _, _ = self.fetch_url(robots_url)
        robots_txt: Optional[str] = None
        robots_available = False
        if status == 200 and body is not None:
            robots_txt = body.decode("utf-8", errors="replace")
            robots_available = True

        engine = RobotsRulesEngine(robots_txt)
        sitemap_candidates = list(engine.sitemaps) or [f"{base_origin}/sitemap.xml"]
        discovered_from_sitemap: List[str] = []
        sitemap_available = False

        for sm_url in sitemap_candidates[:3]:
            norm_sm = normalize_url(sm_url)
            if not norm_sm:
                continue
            sm_status, _, _, _, sm_body, _, _ = self.fetch_url(norm_sm)
            if sm_status == 200 and sm_body:
                sitemap_available = True
                discovered_from_sitemap.extend(
                    self._parse_sitemap_xml(
                        sm_body.decode("utf-8", errors="replace"), target_domain
                    )
                )

        seen: Set[str] = set()
        unique_urls: List[str] = []
        for u in discovered_from_sitemap:
            if u not in seen:
                seen.add(u)
                unique_urls.append(u)

        return robots_txt, engine, unique_urls, sitemap_available, robots_available
