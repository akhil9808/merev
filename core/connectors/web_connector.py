"""
Nexora AI OS — Learning / WebConnector
========================================
Ingests web page content into the Nexora memory system.

What it ingests
---------------
* Page title and meta description
* Main body text (article / content / main element — not nav/footer/ads)
* Author and published date where available
* Canonical URL and domain

What it does NOT do
-------------------
* Does not execute JavaScript (static HTML fetch only)
* Does not handle login-gated content
* Does not store images or media files
* Does not crawl links — each URL is an explicit ingestion request

HTML parsing backends (in priority order)
------------------------------------------
1. BeautifulSoup4 (pip install beautifulsoup4)
   Robust HTML parsing with semantic element detection.  Preferred.

2. stdlib html.parser fallback
   Regex-based text extraction when BS4 is unavailable.  Lower quality
   but zero extra dependencies.

Robots.txt
----------
The connector honours robots.txt by default.  Pass respect_robots=False
to skip this check (useful for local/dev environments).

Output
------
Returns a raw dict matching ContentNormalizer.from_web() schema.
"""

from __future__ import annotations

import os
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from typing import Optional


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

# HTTP request timeout in seconds
_REQUEST_TIMEOUT = 15

# Maximum bytes to download per page (2 MB default)
_MAX_RESPONSE_BYTES = 2_000_000

# Delay between requests to the same domain (seconds)
_POLITENESS_DELAY = 1.0

# Tags whose content should be skipped entirely (navigation, ads, etc.)
_SKIP_TAGS = {
    "nav", "header", "footer", "aside", "script", "style",
    "noscript", "iframe", "form", "button", "select", "option",
    "input", "textarea", "svg", "figure",
}

# Tags that represent the main content of a page
_CONTENT_TAGS = {
    "article", "main", "section", "div",
    "p", "h1", "h2", "h3", "h4", "h5", "h6",
    "li", "blockquote", "pre", "code",
}


# ---------------------------------------------------------------------------
# MINIMAL HTML TEXT EXTRACTOR (stdlib fallback)
# ---------------------------------------------------------------------------

class _MinimalHTMLExtractor(HTMLParser):
    """
    Lightweight HTML text extractor using Python's stdlib html.parser.

    Used as a fallback when BeautifulSoup4 is not installed.
    Strips tags, collects text content, skips script/style sections.
    """

    def __init__(self):
        super().__init__()
        self._skip   = False
        self._depth  = 0
        self._texts  = []
        self._title  = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in ("script", "style", "nav", "footer", "header"):
            self._skip  = True
            self._depth = 1
        if t == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("script", "style", "nav", "footer", "header"):
            self._skip  = False
            self._depth = 0
        if t == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._skip:
            return
        stripped = data.strip()
        if not stripped:
            return
        if self._in_title:
            self._title = stripped
        else:
            self._texts.append(stripped)

    @property
    def title(self) -> str:
        return self._title

    @property
    def body_text(self) -> str:
        return " ".join(self._texts)


# ---------------------------------------------------------------------------
# WEB CONNECTOR
# ---------------------------------------------------------------------------

class WebConnector:
    """
    Fetches and normalizes web page content for Nexora ingestion.

    Usage
    -----
        connector = WebConnector()

        raw = connector.fetch_url("https://example.com/article")

        # Pass raw to ContentNormalizer
        content = normalizer.from_web(raw)

    Politeness
    ----------
    A per-domain delay of _POLITENESS_DELAY seconds is enforced between
    consecutive requests to the same domain.  This dict is in-process only
    and resets on restart.
    """

    def __init__(
        self,
        respect_robots: bool = True,
        max_response_bytes: int = _MAX_RESPONSE_BYTES,
    ):

        self._respect_robots = respect_robots
        self._max_response_bytes = max(4096, int(max_response_bytes))
        self._has_bs4        = self._check_bs4()
        self._last_fetch: dict[str, float] = {}   # domain → last fetch time

        print(
            "[WebConnector] Ready — "
            f"bs4: {'yes' if self._has_bs4 else 'no (stdlib fallback)'}, "
            f"robots: {'respected' if respect_robots else 'ignored'}"
        )

    # ---------------------------------------------------------
    # FETCH URL
    # ---------------------------------------------------------

    def fetch_url(self, url: str) -> dict:
        """
        Fetch and parse a single web page.

        Parameters
        ----------
        url : Fully qualified URL (https:// or http://)

        Returns
        -------
        Raw dict for ContentNormalizer.from_web().
        On error returns a dict with an "error" key.
        """
        url = url.strip()

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        parsed  = urllib.parse.urlparse(url)
        domain  = parsed.netloc.lower()

        # Check robots.txt
        if self._respect_robots and not self._is_allowed(url, domain):
            return {"error": f"Blocked by robots.txt: {url}"}

        # Per-domain politeness delay
        self._polite_wait(domain)

        print(f"[WebConnector] Fetching: {url}")

        # Fetch HTML
        html = self._fetch_html(url)

        if html is None:
            return {"error": f"Failed to fetch: {url}"}

        # Parse HTML
        if self._has_bs4:
            parsed_data = self._parse_with_bs4(html, url)
        else:
            parsed_data = self._parse_with_stdlib(html, url)

        parsed_data["url"]    = url
        parsed_data["domain"] = domain

        print(
            f"[WebConnector] Parsed: {domain} — "
            f"{len(parsed_data.get('body_text', ''))} chars"
        )

        return parsed_data

    # ---------------------------------------------------------
    # FETCH MULTIPLE URLS
    # ---------------------------------------------------------

    def fetch_urls(
        self,
        urls:  list,
        delay: float = _POLITENESS_DELAY,
    ) -> list:
        """
        Fetch multiple URLs sequentially.

        Returns a list of raw dicts (one per URL, in order).
        Errors are included inline — they do not stop processing.
        """
        results = []

        for url in urls:
            result = self.fetch_url(url)
            results.append(result)
            time.sleep(delay)

        return results

    # ---------------------------------------------------------
    # HTML PARSING — BeautifulSoup4
    # ---------------------------------------------------------

    def _parse_with_bs4(self, html: str, url: str) -> dict:
        """
        Parse HTML with BeautifulSoup4.

        Extracts:
          - Title (from <title> or <h1>)
          - Meta description
          - Author (from meta author or article:author)
          - Published date (from meta / <time> element)
          - Body text (article/main/p content, excluding nav/ads)
        """
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")

        # ── Title ─────────────────────────────────────────────────────
        title = ""
        title_tag = soup.find("title")
        if title_tag:
            title = title_tag.get_text(strip=True)

        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()

        # ── Meta description ──────────────────────────────────────────
        description = ""
        meta_desc = (
            soup.find("meta", attrs={"name": "description"})
            or soup.find("meta", property="og:description")
        )
        if meta_desc and meta_desc.get("content"):
            description = meta_desc["content"].strip()

        # ── Author ────────────────────────────────────────────────────
        author = ""
        meta_author = soup.find("meta", attrs={"name": "author"})
        if meta_author and meta_author.get("content"):
            author = meta_author["content"].strip()

        # ── Published date ────────────────────────────────────────────
        published_at = ""
        time_elem = soup.find("time")
        if time_elem and time_elem.get("datetime"):
            published_at = time_elem["datetime"].strip()
        if not published_at:
            meta_pub = soup.find(
                "meta",
                attrs={"property": re.compile(r"article:published", re.I)},
            )
            if meta_pub and meta_pub.get("content"):
                published_at = meta_pub["content"].strip()

        # ── Language ──────────────────────────────────────────────────
        language = "en"
        html_tag = soup.find("html")
        if html_tag and html_tag.get("lang"):
            language = html_tag["lang"].split("-")[0].lower()

        # ── Body text ─────────────────────────────────────────────────
        # Remove boilerplate elements
        for tag in soup(["script", "style", "nav", "footer", "header",
                         "aside", "iframe", "noscript"]):
            tag.decompose()

        # Prefer semantic content containers.
        # Many documentation systems use div[role="main"] / .body / .document
        # instead of <article> or <main>.
        content_elem = (
            soup.find(attrs={"role": "main"})
            or soup.find("article")
            or soup.find("main")
            or soup.find(id=re.compile(r"content|article|main|post", re.I))
            or soup.find(
                class_=re.compile(
                    r"(^|\\s)(body|document)(\\s|$)",
                    re.I,
                )
            )
            or soup.find("body")
        )

        body_text = ""
        if content_elem:
            body_text = content_elem.get_text(separator=" ", strip=True)

        # Collapse whitespace
        body_text = re.sub(r"\s+", " ", body_text).strip()

        # Tags from meta keywords
        tags = []
        meta_kw = soup.find("meta", attrs={"name": "keywords"})
        if meta_kw and meta_kw.get("content"):
            tags = [k.strip() for k in meta_kw["content"].split(",") if k.strip()]

        return {
            "title":            title,
            "meta_description": description,
            "body_text":        body_text,
            "author":           author,
            "published_at":     published_at,
            "language":         language,
            "tags":             tags[:10],
        }

    # ---------------------------------------------------------
    # HTML PARSING — stdlib fallback
    # ---------------------------------------------------------

    def _parse_with_stdlib(self, html: str, url: str) -> dict:
        """
        Parse HTML using Python's stdlib html.parser.
        Lower quality than BS4 but zero extra dependencies.
        """
        extractor = _MinimalHTMLExtractor()

        try:
            extractor.feed(html)
        except Exception:
            pass

        # Extract meta description via regex (simpler than full tree walk)
        description = ""
        m = re.search(
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)',
            html,
            re.I,
        )
        if m:
            description = m.group(1).strip()

        # Extract language from html tag
        language = "en"
        m_lang = re.search(r'<html[^>]+lang=["\']([a-z]{2})', html, re.I)
        if m_lang:
            language = m_lang.group(1).lower()

        return {
            "title":            extractor.title,
            "meta_description": description,
            "body_text":        extractor.body_text,
            "author":           "",
            "published_at":     "",
            "language":         language,
            "tags":             [],
        }

    # ---------------------------------------------------------
    # HTML FETCH
    # ---------------------------------------------------------

    def _fetch_html(self, url: str) -> Optional[str]:
        """
        HTTP GET the URL and return the HTML string.
        Returns None on any error.
        """
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; Nexora-AI-OS/1.0; "
                "+https://github.com/nexora-ai)"
            ),
            "Accept":          "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "identity",
        }

        try:
            req  = urllib.request.Request(url, headers=headers)
            resp = urllib.request.urlopen(req, timeout=_REQUEST_TIMEOUT)

            # Content-Type check: skip non-HTML responses
            content_type = resp.headers.get("Content-Type", "")
            if "html" not in content_type.lower():
                return None

            chunks = []
            total = 0
            truncated = False
            while total < self._max_response_bytes:
                chunk = resp.read(min(16384, self._max_response_bytes - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total >= self._max_response_bytes:
                truncated = True
            data = b"".join(chunks)
            if truncated:
                print(
                    f"[WebConnector] Response truncated at {self._max_response_bytes} bytes: {url}"
                )

            # Detect encoding from headers or meta charset
            charset = "utf-8"
            if "charset=" in content_type:
                charset = content_type.split("charset=")[-1].strip()

            return data.decode(charset, errors="replace")

        except Exception as e:
            print(f"[WebConnector] Fetch error {url}: {e}")
            return None

    # ---------------------------------------------------------
    # ROBOTS.TXT
    # ---------------------------------------------------------

    def _is_allowed(self, url: str, domain: str) -> bool:
        """
        Check robots.txt for the given domain.
        Returns True if fetching is permitted (or on any error).
        """
        parsed = urllib.parse.urlparse(url)
        robots_url = f"{parsed.scheme}://{domain}/robots.txt"

        try:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(robots_url)
            rp.read()
            return rp.can_fetch("Nexora-AI-OS", url)
        except Exception:
            # If robots.txt is unreachable, allow by default
            return True

    # ---------------------------------------------------------
    # POLITENESS DELAY
    # ---------------------------------------------------------

    def _polite_wait(self, domain: str):
        """
        Wait up to _POLITENESS_DELAY seconds since last request to domain.
        """
        last = self._last_fetch.get(domain, 0.0)
        elapsed = time.time() - last

        if elapsed < _POLITENESS_DELAY:
            time.sleep(_POLITENESS_DELAY - elapsed)

        self._last_fetch[domain] = time.time()

    # ---------------------------------------------------------
    # BS4 CHECK
    # ---------------------------------------------------------

    def _check_bs4(self) -> bool:
        try:
            import bs4  # noqa: F401
            return True
        except ImportError:
            return False

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "bs4_available":   self._has_bs4,
            "respect_robots":  self._respect_robots,
            "request_timeout": _REQUEST_TIMEOUT,
            "max_bytes":       _MAX_RESPONSE_BYTES,
        }
