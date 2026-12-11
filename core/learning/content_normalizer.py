"""
Nexora AI OS — Learning / ContentNormalizer
============================================
Converts heterogeneous source content (GitHub, YouTube, Web, Browser)
into a single canonical NormalizedContent schema that the rest of the
Nexora learning pipeline consumes.

Design principles
-----------------
* Single schema — all sources produce the same output shape.
* No cloud dependencies — all normalization is local string processing.
* Future-proof — the schema has reserved fields for multimodal content
  (images, audio) without requiring them now.
* Lossy-safe — missing fields are filled with safe defaults so downstream
  code never receives None for expected fields.
* Immutable output — NormalizedContent is a dataclass; callers must not
  mutate it after creation.

Schema fields
-------------
  source_type     : str   — "github" | "youtube" | "web" | "browser"
  source_url      : str   — canonical URL or URI for this content
  title           : str   — human-readable title
  summary         : str   — short description (1–3 sentences)
  full_text       : str   — full normalized body text
  chunks          : list  — text chunks ready for embedding
  keywords        : list  — extracted keyword strings
  tags            : list  — structural tags ("repo", "video", "article", …)
  language        : str   — ISO 639-1 language code (default "en")
  category        : str   — Nexora category label
  author          : str   — author / channel / org name
  published_at    : str   — ISO-8601 timestamp string (or "")
  content_hash    : str   — SHA-256 of full_text for deduplication
  metadata        : dict  — source-specific extra fields (not for search)
  media_refs      : list  — reserved for future image / video references
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# CHUNK SETTINGS
# ---------------------------------------------------------------------------
# Tune these to balance embedding cost vs. granularity.
# Larger chunks = richer context but more tokens per embedding call.

_DEFAULT_CHUNK_WORDS = 150      # Target words per chunk
_CHUNK_OVERLAP_WORDS = 25       # Words of overlap between adjacent chunks
_MIN_CHUNK_WORDS     = 20       # Chunks shorter than this are dropped


# ---------------------------------------------------------------------------
# NORMALIZED CONTENT SCHEMA
# ---------------------------------------------------------------------------

@dataclass
class NormalizedContent:
    """
    Canonical content unit consumed by KnowledgeIngestor and LearningPipeline.

    All string fields default to "" so callers can safely do `if obj.title`
    without guarding against None.
    """
    source_type:  str       = ""        # "github" | "youtube" | "web" | "browser"
    source_url:   str       = ""        # Canonical URL / URI
    title:        str       = ""        # Human-readable title
    summary:      str       = ""        # 1–3 sentence description
    full_text:    str       = ""        # Full normalized body text
    chunks:       list      = field(default_factory=list)   # Embedding-ready chunks
    keywords:     list      = field(default_factory=list)   # Keyword strings
    tags:         list      = field(default_factory=list)   # Structural tags
    language:     str       = "en"      # ISO 639-1
    category:     str       = "knowledge"                   # Nexora category
    author:       str       = ""        # Author / channel / org
    published_at: str       = ""        # ISO-8601 or ""
    content_hash: str       = ""        # SHA-256 of full_text
    metadata:     dict      = field(default_factory=dict)   # Source-specific extras
    media_refs:   list      = field(default_factory=list)   # Future: image/video refs


# ---------------------------------------------------------------------------
# CONTENT NORMALIZER
# ---------------------------------------------------------------------------

class ContentNormalizer:
    """
    Stateless utility class.  All methods are pure functions wrapped in a
    class for namespace clarity and future dependency injection.

    Usage
    -----
        normalizer = ContentNormalizer()

        # From raw dicts produced by source connectors
        content = normalizer.normalize(source_type="github", raw=raw_dict)

        # Direct constructors (used internally by connectors)
        content = normalizer.from_github(raw_dict)
        content = normalizer.from_youtube(raw_dict)
        content = normalizer.from_web(raw_dict)
        content = normalizer.from_browser(raw_dict)
    """

    def __init__(self):
        print("[ContentNormalizer] Ready")

    # ---------------------------------------------------------
    # PUBLIC DISPATCH
    # ---------------------------------------------------------

    def normalize(
        self,
        source_type: str,
        raw: dict,
    ) -> NormalizedContent:
        """
        Dispatch to the correct source-specific normalizer.

        Parameters
        ----------
        source_type : "github" | "youtube" | "web" | "browser"
        raw         : Raw dict produced by the matching connector

        Returns
        -------
        NormalizedContent with all fields populated (no None values)
        """
        dispatch = {
            "github":  self.from_github,
            "youtube": self.from_youtube,
            "web":     self.from_web,
            "browser": self.from_browser,
            "local":   self.from_local,
        }

        handler = dispatch.get(source_type.lower())

        if handler is None:
            print(
                f"[ContentNormalizer] Unknown source_type '{source_type}', "
                f"using generic fallback"
            )
            return self._generic_fallback(raw)

        return handler(raw)

    # ---------------------------------------------------------
    # GITHUB NORMALIZER
    # ---------------------------------------------------------

    def from_github(self, raw: dict) -> NormalizedContent:
        """
        Normalize a raw GitHub connector dict into NormalizedContent.

        Expected raw keys (all optional — missing keys use safe defaults):
            repo_name, repo_url, description, readme_text, code_snippets,
            topics, language, stars, forks, owner, default_branch,
            pushed_at, file_paths
        """
        repo_name   = raw.get("repo_name", "")
        description = raw.get("description", "")
        readme      = raw.get("readme_text", "")
        code_text   = self._join_code_snippets(raw.get("code_snippets", []))

        # Build full text: README is primary signal, code is secondary
        full_text = self._clean_text(
            "\n\n".join(filter(None, [description, readme, code_text]))
        )

        # Extract keywords from topics + description tokens
        topics   = raw.get("topics", []) or []
        kw_extra = self._extract_keywords(description + " " + readme)
        keywords = list(dict.fromkeys(topics + kw_extra))[:20]

        tags = ["repo", "code", "github"]
        lang = raw.get("language", "")
        if lang:
            tags.append(lang.lower())

        return NormalizedContent(
            source_type  = "github",
            source_url   = raw.get("repo_url", ""),
            title        = repo_name or "Unknown Repository",
            summary      = description[:300] if description else readme[:300],
            full_text    = full_text,
            chunks       = self._chunk_text(full_text),
            keywords     = keywords,
            tags         = tags,
            language     = "en",
            category     = "code",
            author       = raw.get("owner", ""),
            published_at = raw.get("pushed_at", ""),
            content_hash = self._hash(full_text),
            metadata     = {
                "stars":          raw.get("stars", 0),
                "forks":          raw.get("forks", 0),
                "default_branch": raw.get("default_branch", "main"),
                "file_paths":     raw.get("file_paths", []),
                "language":       lang,
            },
        )

    # ---------------------------------------------------------
    # YOUTUBE NORMALIZER
    # ---------------------------------------------------------

    def from_youtube(self, raw: dict) -> NormalizedContent:
        """
        Normalize a raw YouTube connector dict into NormalizedContent.

        Expected raw keys:
            video_id, video_url, title, channel_name, description,
            transcript_text, transcript_chunks, published_at,
            duration_seconds, tags, thumbnail_url
        """
        title       = raw.get("title", "")
        description = raw.get("description", "")
        transcript  = raw.get("transcript_text", "")

        full_text = self._clean_text(
            "\n\n".join(filter(None, [title, description, transcript]))
        )

        kw_from_desc       = self._extract_keywords(description)
        kw_from_transcript = self._extract_keywords(transcript[:1000])
        source_tags        = raw.get("tags", []) or []
        keywords = list(dict.fromkeys(
            source_tags + kw_from_desc + kw_from_transcript
        ))[:20]

        # Use pre-chunked transcript if available, otherwise chunk full text
        pre_chunks = raw.get("transcript_chunks", [])
        if pre_chunks:
            chunks = [
                c if isinstance(c, str) else c.get("text", "")
                for c in pre_chunks
                if c
            ]
        else:
            chunks = self._chunk_text(full_text)

        return NormalizedContent(
            source_type  = "youtube",
            source_url   = raw.get("video_url", ""),
            title        = title or "Untitled Video",
            summary      = description[:300] if description else transcript[:300],
            full_text    = full_text,
            chunks       = chunks,
            keywords     = keywords,
            tags         = ["video", "youtube", "transcript"],
            language     = "en",
            category     = "video",
            author       = raw.get("channel_name", ""),
            published_at = raw.get("published_at", ""),
            content_hash = self._hash(full_text),
            metadata     = {
                "video_id":        raw.get("video_id", ""),
                "duration_seconds": raw.get("duration_seconds", 0),
                "thumbnail_url":   raw.get("thumbnail_url", ""),
            },
        )

    # ---------------------------------------------------------
    # WEB NORMALIZER
    # ---------------------------------------------------------

    def from_web(self, raw: dict) -> NormalizedContent:
        """
        Normalize a raw web connector dict into NormalizedContent.

        Expected raw keys:
            url, title, body_text, meta_description, author, published_at,
            domain, language, tags
        """
        body_text   = raw.get("body_text", "")
        description = raw.get("meta_description", "")
        title       = raw.get("title", "")

        full_text = self._clean_text(
            "\n\n".join(filter(None, [title, description, body_text]))
        )

        keywords = self._extract_keywords(body_text[:2000])
        source_tags = raw.get("tags", []) or []
        tags = list(dict.fromkeys(["article", "web"] + source_tags))

        # Infer category from domain / content heuristics
        category = self._infer_web_category(raw.get("domain", ""), body_text)

        return NormalizedContent(
            source_type  = "web",
            source_url   = raw.get("url", ""),
            title        = title or raw.get("domain", "Untitled Page"),
            summary      = description[:300] if description else body_text[:300],
            full_text    = full_text,
            chunks       = self._chunk_text(full_text),
            keywords     = keywords,
            tags         = tags,
            language     = raw.get("language", "en"),
            category     = category,
            author       = raw.get("author", ""),
            published_at = raw.get("published_at", ""),
            content_hash = self._hash(full_text),
            metadata     = {
                "domain": raw.get("domain", ""),
            },
        )

    # ---------------------------------------------------------
    # BROWSER NORMALIZER
    # ---------------------------------------------------------

    def from_browser(self, raw: dict) -> NormalizedContent:
        """
        Normalize a raw browser history entry into NormalizedContent.

        Browser entries are lightweight — they record *that* a URL was
        visited, not the full page content.  full_text is therefore minimal
        (title + URL) unless a page snapshot was captured.

        Expected raw keys:
            url, title, visit_time, visit_count, typed_count, domain,
            page_snapshot (optional — captured page text)
        """
        title    = raw.get("title", "")
        url      = raw.get("url", "")
        snapshot = raw.get("page_snapshot", "")
        domain   = raw.get("domain", "")

        full_text = self._clean_text(
            "\n\n".join(filter(None, [title, url, snapshot]))
        )

        keywords = self._extract_keywords(title + " " + snapshot[:500])
        tags = ["browser", "history", domain] if domain else ["browser", "history"]

        return NormalizedContent(
            source_type  = "browser",
            source_url   = url,
            title        = title or url,
            summary      = f"Visited: {title or url}",
            full_text    = full_text,
            chunks       = self._chunk_text(full_text) if snapshot else [full_text],
            keywords     = keywords,
            tags         = tags,
            language     = "en",
            category     = "browsing",
            author       = "",
            published_at = raw.get("visit_time", ""),
            content_hash = self._hash(full_text),
            metadata     = {
                "visit_count": raw.get("visit_count", 1),
                "typed_count": raw.get("typed_count", 0),
                "domain":      domain,
            },
        )

    def from_local(self, raw: dict) -> NormalizedContent:
        
        """
        Normalize a local document.

        Local files already use the same schema as web documents,
        so we reuse the web normalizer.
        """

        content = self.from_web(raw)

        content.source_type = "local"

        return content
    

    # ---------------------------------------------------------
    # TEXT CHUNKING
    # ---------------------------------------------------------

    def _chunk_text(
        self,
        text: str,
        chunk_words:   int = _DEFAULT_CHUNK_WORDS,
        overlap_words: int = _CHUNK_OVERLAP_WORDS,
        min_words:     int = _MIN_CHUNK_WORDS,
    ) -> list:
        """
        Split text into overlapping word-count-based chunks.

        Overlap ensures that sentences straddling chunk boundaries are
        represented in both adjacent chunks — improving embedding recall.

        Returns a list of non-empty strings.  Never returns [].
        If text is shorter than min_words, returns [text] unchanged.
        """
        if not text:
            return []

        words = text.split()

        if len(words) <= min_words:
            return [text]

        chunks = []
        start  = 0

        while start < len(words):
            end   = min(start + chunk_words, len(words))
            chunk = " ".join(words[start:end]).strip()

            if len(chunk.split()) >= min_words:
                chunks.append(chunk)

            if end >= len(words):
                break

            # Advance by (chunk_words - overlap_words) to create overlap
            start += max(1, chunk_words - overlap_words)

        return chunks if chunks else [text]

    # ---------------------------------------------------------
    # KEYWORD EXTRACTION
    # ---------------------------------------------------------

    def _extract_keywords(self, text: str, max_keywords: int = 15) -> list:
        """
        Simple frequency-based keyword extraction.

        Removes stop words and short tokens, returns the most frequent
        remaining terms.  Intentionally lightweight — no NLP dependency.
        For richer extraction, plug in a KeyBERT or Yake module here.
        """
        if not text:
            return []

        _STOP = {
            "the", "a", "an", "is", "are", "was", "were", "be", "been",
            "being", "have", "has", "had", "do", "does", "did", "will",
            "would", "could", "should", "may", "might", "shall", "can",
            "to", "of", "in", "on", "at", "by", "for", "with", "about",
            "as", "from", "into", "through", "during", "this", "that",
            "these", "those", "it", "its", "and", "or", "but", "not",
            "no", "so", "if", "then", "than", "when", "where", "which",
            "who", "what", "how", "all", "any", "each", "every", "both",
            "few", "more", "most", "other", "some", "such", "only",
            "own", "same", "just", "very", "also", "i", "you", "he",
            "she", "we", "they", "your", "our", "their", "my",
        }

        # Tokenise: lowercase, keep alphanumeric + hyphens
        tokens = re.findall(r"[a-z][a-z0-9\-]{2,}", text.lower())

        # Count frequency, skip stop words
        freq: dict[str, int] = {}
        for token in tokens:
            if token not in _STOP:
                freq[token] = freq.get(token, 0) + 1

        # Sort by frequency descending, take top N
        sorted_kw = sorted(freq, key=lambda k: freq[k], reverse=True)
        return sorted_kw[:max_keywords]

    # ---------------------------------------------------------
    # HELPERS
    # ---------------------------------------------------------

    def _clean_text(self, text: str) -> str:
        """
        Remove excessive whitespace, null bytes, and control characters.
        Preserves newlines for paragraph structure.
        """
        if not text:
            return ""

        # Remove null bytes and control chars (except \n \t)
        text = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]", " ", text)

        # Collapse runs of spaces/tabs to single space
        text = re.sub(r"[ \t]+", " ", text)

        # Collapse 3+ newlines to 2
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text.strip()

    def _join_code_snippets(self, snippets: list) -> str:
        """
        Join a list of code snippet dicts or strings into a single text block.

        Each snippet dict is expected to have keys: path, content.
        Plain strings are used as-is.
        """
        parts = []

        for s in snippets or []:
            if isinstance(s, dict):
                path    = s.get("path", "")
                content = s.get("content", "")
                if path or content:
                    parts.append(f"# {path}\n{content}" if path else content)
            elif isinstance(s, str) and s.strip():
                parts.append(s)

        return "\n\n".join(parts)

    def _hash(self, text: str) -> str:
        """SHA-256 hex digest of the full text. Used for deduplication."""
        return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()

    def _infer_web_category(self, domain: str, body_text: str) -> str:
        """
        Heuristic category inference for web content.
        Returns a Nexora-compatible category string.
        """
        domain_lower = domain.lower()
        body_lower   = body_text[:500].lower()

        _SIGNALS = {
            "code":     ["github", "stackoverflow", "docs.", "developer",
                         "programming", "python", "javascript", "api"],
            "finance":  ["finance", "bank", "invest", "stock", "crypto",
                         "trading", "market", "economy"],
            "medical":  ["health", "medical", "medicine", "doctor",
                         "hospital", "symptom", "disease"],
            "news":     ["news", "bbc", "cnn", "reuters", "guardian",
                         "nytimes", "techcrunch", "wired"],
            "education":["edu", "course", "learn", "tutorial", "university",
                         "lecture", "lesson"],
        }

        for category, signals in _SIGNALS.items():
            for sig in signals:
                if sig in domain_lower or sig in body_lower:
                    return category

        return "knowledge"

    def _generic_fallback(self, raw: dict) -> NormalizedContent:
        """
        Best-effort normalization for unknown source types.
        Maps common field names and fills everything else with defaults.
        """
        text = (
            raw.get("text", "")
            or raw.get("content", "")
            or raw.get("body", "")
            or raw.get("full_text", "")
        )
        text = self._clean_text(text)

        return NormalizedContent(
            source_type  = raw.get("source_type", "unknown"),
            source_url   = raw.get("url", raw.get("source_url", "")),
            title        = raw.get("title", "Unknown"),
            summary      = text[:300],
            full_text    = text,
            chunks       = self._chunk_text(text),
            keywords     = self._extract_keywords(text),
            tags         = ["unknown"],
            language     = "en",
            category     = "knowledge",
            author       = raw.get("author", ""),
            published_at = raw.get("published_at", ""),
            content_hash = self._hash(text),
            metadata     = raw,
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "default_chunk_words":  _DEFAULT_CHUNK_WORDS,
            "chunk_overlap_words":  _CHUNK_OVERLAP_WORDS,
            "min_chunk_words":      _MIN_CHUNK_WORDS,
            "supported_sources":    ["github", "youtube", "web", "browser"],
        }
