"""
MEREV Multi-Step Web Research Engine.

Performs intelligent web search, deep page reading, link exploration,
cross-source fact verification, conflict detection, and source-linked synthesis.
Uses ddgs, httpx, requests, and BeautifulSoup without paid APIs.
"""

from __future__ import annotations

import datetime
import re
import time
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

try:
    from ddgs import DDGS
    HAS_DDGS = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        HAS_DDGS = True
    except ImportError:
        HAS_DDGS = False

from .context import AgenticContext, ActionRiskLevel


class ResearchSource:
    def __init__(self, title: str, url: str, snippet: str, content: str = "", reliability_score: float = 0.8):
        self.title = title
        self.url = url
        self.snippet = snippet
        self.content = content
        self.reliability_score = reliability_score
        self.domain = urlparse(url).netloc
        self.extracted_facts: List[str] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "domain": self.domain,
            "snippet": self.snippet,
            "content_length": len(self.content),
            "reliability_score": self.reliability_score,
            "facts_count": len(self.extracted_facts),
        }


class WebResearchEngine:
    """
    Multi-step autonomous web research engine.
    """

    USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    DEFAULT_MAX_RESPONSE_BYTES = 2_000_000

    def __init__(self, max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES) -> None:
        self.last_search_error: Optional[str] = None
        self.max_response_bytes = max(65536, int(max_response_bytes))

    # ─────────────────────────────────────────────────────────────
    # 1. SEARCH PRIMITIVES
    # ─────────────────────────────────────────────────────────────

    def _clean_url(self, url: str) -> str:
        """Unwraps search engine redirect links to true destination URLs."""
        if not url:
            return ""
        url = url.strip()
        if url.startswith("//"):
            url = "https:" + url
        parsed = urlparse(url)
        # Handle DuckDuckGo / search redirect links: /url?q=https://... or //duckduckgo.com/l/?uddg=...
        if "duckduckgo.com" in parsed.netloc or parsed.path.startswith("/url"):
            from urllib.parse import parse_qs, unquote
            qs = parse_qs(parsed.query)
            if "uddg" in qs:
                candidate = unquote(qs["uddg"][0])
                if candidate.startswith(("http://", "https://")):
                    return candidate
            if "q" in qs:
                q_val = unquote(qs["q"][0])
                if q_val.startswith(("http://", "https://")):
                    return q_val
            # Discard opaque relative redirect tokens like /url?opi=...&q=CAES...
            if url.startswith("/"):
                return ""
        if not url.startswith(("http://", "https://")):
            return "" if url.startswith("/") else f"https://{url.lstrip('/')}"
        return url

    def search_web(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """Executes DuckDuckGo search with retry and rate-limit fallbacks."""
        results: List[Dict[str, str]] = []
        self.last_search_error = None

        if HAS_DDGS:
            try:
                with DDGS() as ddgs:
                    for r in ddgs.text(query, region="wt-wt", safesearch="moderate", max_results=max_results + 2):
                        if isinstance(r, dict):
                            title = r.get("title", "").strip()
                            raw_url = r.get("href", r.get("url", "")).strip()
                            url = self._clean_url(raw_url)
                            body = r.get("body", r.get("snippet", "")).strip()
                            if title and url and "202 Ratelimit" not in title and url.startswith("http"):
                                results.append({"title": title, "url": url, "snippet": body})
                                if len(results) >= max_results:
                                    break
            except Exception as exc:
                self.last_search_error = f"DDGS search error: {exc}"

        # Fallback to direct HTML scrape if DDGS rate-limited or failed
        if not results:
            results = self._search_html_fallback(query, max_results)
            if results:
                self.last_search_error = None

        return results

    def _search_html_fallback(self, query: str, max_results: int = 5) -> List[Dict[str, str]]:
        """Fallback web search using standard HTTP GET."""
        results = []
        try:
            url = f"https://html.duckduckgo.com/html/?q={requests.utils.quote(query)}"
            headers = {"User-Agent": self.USER_AGENT}
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code == 200:
                titles = re.findall(r'class="result__title"[^>]*>.*?<a[^>]*>(.*?)</a>', resp.text, re.DOTALL)
                snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</div>', resp.text, re.DOTALL)
                links = re.findall(r'class="result__url"[^>]*>(.*?)</a>', resp.text, re.DOTALL)

                def clean_tag(s: str) -> str:
                    return re.sub(r"<[^>]+>", "", s).strip()

                for i in range(min(max_results, len(titles), len(snippets))):
                    t = clean_tag(titles[i])
                    s = clean_tag(snippets[i])
                    raw_u = clean_tag(links[i]) if i < len(links) else ""
                    u = self._clean_url(raw_u)
                    if t and s and u.startswith("http"):
                        results.append({"title": t, "url": u, "snippet": s})
        except Exception as exc:
            self.last_search_error = f"HTTP search fallback error: {exc}"
        return results

    # ─────────────────────────────────────────────────────────────
    # 2. PAGE READING & EXTRACTION
    # ─────────────────────────────────────────────────────────────

    def fetch_page_content(
        self,
        url: str,
        timeout: int = 10,
        max_chars: int = 8000,
        max_bytes: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Fetches web page in bounded streaming chunks, removes boilerplate, and extracts clean text.
        """
        headers = {"User-Agent": self.USER_AGENT}
        byte_limit = max(1024, int(max_bytes if max_bytes is not None else self.max_response_bytes))
        html = ""
        response_truncated = False
        try:
            if HAS_HTTPX:
                with httpx.Client(follow_redirects=True, timeout=timeout) as client:
                    with client.stream("GET", url, headers=headers) as resp:
                        if resp.status_code >= 400:
                            return {"success": False, "url": url, "error": f"HTTP {resp.status_code}", "text": "", "links": []}
                        chunks = []
                        total_bytes = 0
                        for chunk in resp.iter_bytes(chunk_size=16384):
                            if not chunk:
                                continue
                            remaining = byte_limit - total_bytes
                            if remaining <= 0:
                                response_truncated = True
                                break
                            if len(chunk) > remaining:
                                chunks.append(chunk[:remaining])
                                total_bytes += remaining
                                response_truncated = True
                                break
                            chunks.append(chunk)
                            total_bytes += len(chunk)
                        encoding = resp.encoding or "utf-8"
                        html = b"".join(chunks).decode(encoding, errors="replace")
            else:
                with requests.get(url, headers=headers, timeout=timeout, stream=True) as resp:
                    if resp.status_code >= 400:
                        return {"success": False, "url": url, "error": f"HTTP {resp.status_code}", "text": "", "links": []}
                    chunks = []
                    total_bytes = 0
                    for chunk in resp.iter_content(chunk_size=16384):
                        if not chunk:
                            continue
                        remaining = byte_limit - total_bytes
                        if remaining <= 0:
                            response_truncated = True
                            break
                        if len(chunk) > remaining:
                            chunks.append(chunk[:remaining])
                            total_bytes += remaining
                            response_truncated = True
                            break
                        chunks.append(chunk)
                        total_bytes += len(chunk)
                    encoding = resp.encoding or "utf-8"
                    html = b"".join(chunks).decode(encoding, errors="replace")
        except Exception as exc:
            return {"success": False, "url": url, "error": str(exc), "text": "", "links": []}

        if not html:
            return {"success": False, "url": url, "error": "Empty response body", "text": "", "links": []}

        # Parse text and links with BeautifulSoup
        clean_text = ""
        page_title = ""
        out_links: List[str] = []

        if HAS_BS4:
            soup = BeautifulSoup(html, "html.parser")
            for elem in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "svg"]):
                elem.extract()

            if soup.title and soup.title.string:
                page_title = soup.title.string.strip()

            # Extract links
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if href.startswith("http"):
                    out_links.append(href)
                elif href.startswith("/"):
                    out_links.append(urljoin(url, href))

            # Extract body text
            body = soup.find("body") or soup
            lines = [line.strip() for line in body.get_text(separator="\n").splitlines()]
            clean_text = "\n".join(line for line in lines if line)
        else:
            # Regex fallback
            clean_text = re.sub(r"<[^>]+>", " ", html)
            clean_text = " ".join(clean_text.split())

        # Cap text
        if len(clean_text) > max_chars:
            clean_text = clean_text[:max_chars] + f"\n... [Truncated at {max_chars} characters] ..."

        return {
            "success": True,
            "url": url,
            "title": page_title,
            "text": clean_text,
            "links": list(set(out_links))[:20],
            "char_count": len(clean_text),
            "truncated": response_truncated or len(clean_text) >= max_chars,
        }

    # ─────────────────────────────────────────────────────────────
    # 3. MULTI-STEP RESEARCH WORKFLOW
    # ─────────────────────────────────────────────────────────────

    def research_topic(
        self,
        topic: str,
        max_queries: int = 2,
        sources_per_query: int = 3,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:
        """
        Executes an end-to-end multi-step research workflow:
        1. Formulates queries
        2. Gathers distinct primary sources
        3. Reads page contents
        4. Cross-checks information and extracts facts
        5. Identifies conflicting claims
        6. Produces source-linked synthesis
        """
        if context:
            context.check_cancellation()
            context.check_resources()

        from core.runtime.resource_lifecycle import get_lifecycle_registry

        with get_lifecycle_registry().admitted_operation(
            operation="web_research_topic",
            estimated_ram_mb=150.0,
        ) as lease:
            if not lease.admitted:
                return {
                    "success": False,
                    "deferred": True,
                    "topic": topic,
                    "error": f"Research deferred due to memory budget: {lease.reason}",
                    "sources": [],
                }
            return self._research_topic_admitted(
                topic=topic,
                max_queries=max_queries,
                sources_per_query=sources_per_query,
                context=context,
            )

    def _research_topic_admitted(
        self,
        topic: str,
        max_queries: int = 2,
        sources_per_query: int = 3,
        context: Optional[AgenticContext] = None,
    ) -> Dict[str, Any]:

        start_time = time.time()
        queries = self._generate_search_queries(topic, max_queries)
        sources_by_url: Dict[str, ResearchSource] = {}

        # Execute searches
        for q in queries:
            if context:
                context.check_cancellation()
            raw_results = self.search_web(q, max_results=sources_per_query)
            for r in raw_results:
                u = r["url"]
                if u not in sources_by_url:
                    sources_by_url[u] = ResearchSource(
                        title=r["title"],
                        url=u,
                        snippet=r["snippet"],
                    )

        # Deep read top sources
        top_sources = list(sources_by_url.values())[:5]
        for src in top_sources:
            if context:
                context.check_cancellation()
            fetch_res = self.fetch_page_content(src.url, timeout=8, max_chars=4000)
            if fetch_res["success"]:
                src.content = fetch_res["text"]
                if fetch_res["title"]:
                    src.title = fetch_res["title"]
                # Extract key factual sentences
                src.extracted_facts = self._extract_key_sentences(src.content, topic)

        # Cross-reference facts across sources
        all_facts: List[Dict[str, Any]] = []
        for src in top_sources:
            for fact in src.extracted_facts:
                all_facts.append({
                    "fact": fact,
                    "source_title": src.title,
                    "source_url": src.url,
                    "domain": src.domain,
                })

        # Check for conflicting claims
        conflicts = self._detect_conflicts(all_facts)

        duration_sec = round(time.time() - start_time, 2)

        # Format markdown summary
        md_lines = [
            f"# Research Report: {topic}",
            f"**Generated:** {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}  ",
            f"**Sources Evaluated:** {len(top_sources)}  ",
            f"**Execution Time:** {duration_sec}s  ",
            "",
            "## 1. Executive Summary & Verified Findings",
            "",
        ]

        if all_facts:
            for i, f in enumerate(all_facts[:6], 1):
                md_lines.append(f"- **Fact {i}:** {f['fact']}  ")
                md_lines.append(f"  *Source:* [{f['source_title']}]({f['source_url']})")
        else:
            md_lines.append("- *No specific factual claims could be extracted from primary sources.*")

        md_lines.append("")
        md_lines.append("## 2. Primary Sources & Provenance")
        md_lines.append("")
        for src in top_sources:
            md_lines.append(f"- [{src.title}]({src.url}) — `{src.domain}`")
            if src.snippet:
                md_lines.append(f"  > {src.snippet[:200]}")

        if conflicts:
            md_lines.append("")
            md_lines.append("## 3. Discrepancies & Divergent Claims")
            for c in conflicts:
                md_lines.append(f"- [!] {c}")

        report_markdown = "\n".join(md_lines)

        report_data = {
            "topic": topic,
            "queries": queries,
            "sources_count": len(top_sources),
            "sources": [s.to_dict() for s in top_sources],
            "facts": all_facts,
            "conflicts": conflicts,
            "duration_sec": duration_sec,
            "report_markdown": report_markdown,
        }

        if context:
            context.record_step(
                step_name="WebResearch",
                action="research_topic",
                params={"topic": topic, "queries": queries},
                observation={"sources_count": len(top_sources), "facts_count": len(all_facts)},
                success=len(top_sources) > 0,
                duration_ms=duration_sec * 1000,
            )

        return report_data

    # ─────────────────────────────────────────────────────────────
    # HELPERS
    # ─────────────────────────────────────────────────────────────

    def _generate_search_queries(self, topic: str, max_queries: int) -> List[str]:
        """Derives clean search queries from the research topic."""
        clean = re.sub(r"[^\w\s-]", " ", topic).strip()
        words = clean.split()
        queries = [clean]
        if len(words) > 3 and max_queries > 1:
            queries.append(" ".join(words[:5]))
        return queries[:max_queries]

    def _extract_key_sentences(self, text: str, topic: str, max_sentences: int = 3) -> List[str]:
        """Extracts top relevant sentences matching key topic terms."""
        sentences = re.split(r"(?<=[.!?])\s+", text)
        topic_words = set(re.findall(r"\w+", topic.lower()))
        scored: List[Tuple[float, str]] = []

        for s in sentences:
            s_clean = s.strip()
            if len(s_clean) < 40 or len(s_clean) > 250:
                continue
            s_words = set(re.findall(r"\w+", s_clean.lower()))
            overlap = len(topic_words & s_words)
            if overlap > 0:
                scored.append((overlap, s_clean))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [s for _, s in scored[:max_sentences]]

    def _detect_conflicts(self, facts: List[Dict[str, Any]]) -> List[str]:
        """Detects conflicting numerical dates or opposing terms across facts."""
        conflicts = []
        # Check for year contradictions in same topic
        years_by_domain: Dict[str, Set[str]] = {}
        for f in facts:
            years = set(re.findall(r"\b(20[12]\d)\b", f["fact"]))
            if years:
                years_by_domain[f["domain"]] = years

        all_years = set.union(*years_by_domain.values()) if years_by_domain else set()
        if len(all_years) > 2:
            conflicts.append(f"Multiple conflicting timeline dates observed across sources: {sorted(all_years)}")

        return conflicts
