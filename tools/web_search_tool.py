"""
Nexora — Web Search Tool
Uses DuckDuckGo via ddgs with retry + rate limit handling.
Falls back to urllib if ddgs fails entirely.
"""

# Canonical capability required by this provider.
required_capability = "network"


import time
import urllib.request
import urllib.parse
import re


def _search_ddgs(query: str, max_results: int = 5) -> list:
    """Primary search via ddgs. Retries once on rate limit."""
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS
        except ImportError:
            return []

    for attempt in range(2):
        try:
            results = []
            with DDGS() as ddgs:
                for r in ddgs.text(
                    query,
                    region="wt-wt",
                    safesearch="moderate",
                    max_results=max_results + 3,  # fetch extra to filter
                ):
                    if not isinstance(r, dict):
                        continue

                    title   = r.get("title", "").strip()
                    link    = r.get("href", r.get("url", "")).strip()
                    snippet = r.get("body", r.get("snippet", "")).strip()

                    if not title or len(title) < 5:
                        continue
                    if "202 Ratelimit" in snippet or "202 Ratelimit" in title:
                        raise Exception("Rate limited by DuckDuckGo")

                    results.append({
                        "title":   title,
                        "link":    link,
                        "snippet": snippet,
                    })

                    if len(results) >= max_results:
                        break

            if results:
                return results

        except Exception as e:
            err = str(e).lower()
            if "rate" in err or "429" in err or "202" in err:
                if attempt == 0:
                    print("[WebSearch] Rate limited — waiting 3s before retry")
                    time.sleep(3)
                    continue
            # Non-rate-limit error — don't retry
            print(f"[WebSearch] ddgs error: {e}")
            break

    return []


def _search_fallback(query: str) -> list:
    """
    Fallback: fetch DuckDuckGo HTML and extract titles/snippets.
    No API key needed. Best-effort.
    """
    try:
        encoded = urllib.parse.quote_plus(query)
        url     = f"https://html.duckduckgo.com/html/?q={encoded}"
        req     = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read(512_000).decode("utf-8", errors="ignore")

        # Extract result snippets from DDG HTML
        titles   = re.findall(r'class="result__title"[^>]*>.*?<a[^>]*>(.*?)</a>', html, re.DOTALL)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</div>', html, re.DOTALL)
        links    = re.findall(r'class="result__url"[^>]*>(.*?)</a>', html, re.DOTALL)

        # Strip HTML tags
        def strip(s):
            return re.sub(r"<[^>]+>", "", s).strip()

        results = []
        for i in range(min(5, len(titles), len(snippets))):
            title   = strip(titles[i])
            snippet = strip(snippets[i])
            link    = strip(links[i]) if i < len(links) else ""
            if title and snippet:
                results.append({"title": title, "link": link, "snippet": snippet})

        return results

    except Exception as e:
        print(f"[WebSearch] Fallback error: {e}")
        return []


def run(query: str) -> str:
    if not query or not query.strip():
        return "[ERROR] No search query provided"

    query = query.strip()

    # Try primary search
    results = _search_ddgs(query)

    # Try fallback if primary failed or rate limited
    if not results:
        print("[WebSearch] Primary failed — trying fallback")
        results = _search_fallback(query)

    if not results:
        return "[ERROR] Search unavailable — DuckDuckGo rate limited. Try again in 10 seconds."

    formatted = []
    for i, r in enumerate(results, 1):
        title   = r.get("title", "No title")
        snippet = r.get("snippet", "")
        link    = r.get("link", "")
        formatted.append(f"{i}. {title}\n{snippet}\n{link}")

    return "\n\n".join(formatted)