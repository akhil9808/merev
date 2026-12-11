"""
Nexora AI OS — Learning / KnowledgeIngestor
============================================
Unified single-entry-point interface for all external knowledge ingestion.

KnowledgeIngestor is the public API that application code calls.  It
delegates to:

    Source Connectors     — fetch raw content from GitHub / YouTube / Web /
                            Browser
    ContentNormalizer     — convert raw dicts to NormalizedContent schema
    LearningPipeline      — chunk, embed, and index into MemoryPipeline
    SourceTracker         — record provenance and deduplication state

Design
------
* Single-method ingestion:  ingestor.ingest(source_type, url_or_data)
* Typed convenience methods: ingest_github(), ingest_youtube(),
                              ingest_url(), ingest_browser_history()
* All methods return an IngestionResult with full audit trail
* Deduplication is enforced before any network call is made
* All errors are caught and surfaced in the result — nothing propagates

Thread safety
-------------
Each KnowledgeIngestor instance maintains its own connector instances.
Do not share connector instances across threads; create one
KnowledgeIngestor per worker thread if parallel ingestion is needed.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional


# ---------------------------------------------------------------------------
# INGESTION RESULT
# ---------------------------------------------------------------------------

@dataclass
class IngestionResult:
    """
    Audit record for a single ingestion operation.

    Returned by every KnowledgeIngestor method.  Always created — never None.
    On failure, success=False and error is populated.
    """
    success:       bool  = False
    source_type:   str   = ""
    source_url:    str   = ""
    title:         str   = ""
    category:      str   = ""
    chunk_count:   int   = 0
    skipped:       bool  = False
    skip_reason:   str   = ""
    error:         str   = ""
    duration_ms:   int   = 0
    content_hash:  str   = ""
    memory_record_id: str = ""


# ---------------------------------------------------------------------------
# KNOWLEDGE INGESTOR
# ---------------------------------------------------------------------------

class KnowledgeIngestor:
    """
    Unified entry point for all Nexora knowledge ingestion.

    Usage
    -----
        ingestor = KnowledgeIngestor()

        # Ingest a GitHub repo
        result = ingestor.ingest_github("https://github.com/owner/repo")

        # Ingest a YouTube video
        result = ingestor.ingest_youtube("https://www.youtube.com/watch?v=ID")

        # Ingest a web page
        result = ingestor.ingest_url("https://example.com/article")

        # Ingest browser history
        results = ingestor.ingest_browser_history(limit=200)

        # Generic dispatch
        result = ingestor.ingest(source_type="web", url="https://…")
    """

    def __init__(
        self,
        github_token: str = "",
        memory_hub=None,
        tracker=None,
        memory_pipeline=None,
        storage_root=None,
        learning_improvement_coordinator=None,
    ):
        # Lazy-import to avoid hard dependencies at module load time.
        # Each connector is instantiated on first use.
        self._github_token     = github_token
        self._github_connector  = None
        self._youtube_connector = None
        self._web_connector     = None
        self._browser_connector = None
        self._local_connector   = None

        # These are always instantiated eagerly (no heavy deps)
        from core.learning.content_normalizer import ContentNormalizer
        from core.learning.source_tracker     import SourceTracker
        from core.learning.learning_pipeline  import LearningPipeline

        self._memory_hub = memory_hub
        self._learning_improvement_coordinator = (
            learning_improvement_coordinator
        )

        # A supplied MemoryHub is authoritative for storage location.
        # Otherwise an explicit storage_root controls all downstream
        # learning persistence.
        if storage_root is None and memory_hub is not None:
            storage_root = getattr(memory_hub, "_storage_root", None)

        self._storage_root = (
            str(storage_root)
            if storage_root is not None
            else None
        )

        self._normalizer = ContentNormalizer()

        if tracker is not None:
            self._tracker = tracker
        else:
            if self._storage_root is not None:
                from pathlib import Path
                self._tracker = SourceTracker(
                    db_path=str(
                        Path(self._storage_root)
                        / "nexora_sources.db"
                    )
                )
            else:
                self._tracker = SourceTracker()

        self._pipeline   = LearningPipeline(
            normalizer=self._normalizer,
            tracker=self._tracker,
            memory_pipeline=memory_pipeline,
            memory_hub=memory_hub,
            storage_root=self._storage_root,
        )

        print("[KnowledgeIngestor] Ready")

    # ---------------------------------------------------------
    # GENERIC INGEST
    # ---------------------------------------------------------

    def ingest(
        self,
        source_type: str,
        url:         str  = "",
        raw:         dict = None,
        force:       bool = False,
    ) -> IngestionResult:
        """
        Generic ingestion entry point.

        Parameters
        ----------
        source_type : "github" | "youtube" | "web" | "local"
        url         : Source URL (required for github/youtube/web)
        raw         : Pre-fetched raw dict (skip fetch step if provided)
        force       : Re-ingest even if URL was already ingested

        Returns
        -------
        IngestionResult
        """
        dispatch = {
            "github":  self.ingest_github,
            "youtube": self.ingest_youtube,
            "web":     self.ingest_url,
            "local":   self.ingest_local,
        }

        handler = dispatch.get(source_type.lower())

        if handler is None:
            return IngestionResult(
                source_type=source_type,
                source_url=url,
                error=f"Unknown source_type: '{source_type}'",
            )

        if raw:
            # Raw dict provided — skip fetch, go straight to pipeline
            return self._run_pipeline(source_type, url, raw, force)

        return handler(url, force=force)

    # ---------------------------------------------------------
    # URL EXTRACTION & TEXT INGESTION
    # ---------------------------------------------------------

    def extract_urls(self, text: str) -> list[str]:
        """
        Extract clean URLs from raw pasted text.
        """
        import re

        # Step 1: split merged URLs
        text = re.sub(
            r'(https?://[^\s]+)(https?://)',
            r'\1 \2',
            text
        )

        # Step 2: grab all raw URLs
        raw_urls = re.findall(
            r'https?://[^\s]+',
            text
        )

        cleaned = []
        normalized_seen = set()

        for url in raw_urls:
            url = url.strip()

            # remove garbage punctuation
            url = url.rstrip(".,);]}>\"'")

            # Clean GitHub repo URLs
            github_match = re.search(
                r'(https://github\.com/[^/\s]+/[^/\s]+)',
                url
            )
            if github_match:
                clean_url = github_match.group(1)
            else:
                # Clean arxiv URLs
                arxiv_match = re.search(
                    r'(https://arxiv\.org/abs/\d+\.\d+)',
                    url
                )
                if arxiv_match:
                    clean_url = arxiv_match.group(1)
                else:
                    # Clean docs/web URLs
                    docs_match = re.search(
                        r'(https://[a-zA-Z0-9\.\-]+(?:/[^\s]*)?)',
                        url
                    )
                    if docs_match:
                        clean_url = docs_match.group(1)
                    else:
                        continue

            blocked_extensions = (
                ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".pdf", ".zip"
            )
            if clean_url.lower().endswith(blocked_extensions):
                continue

            # De-duplicate URLs
            # normalize for uniqueness check: strip trailing slash
            normalized = clean_url.rstrip("/")
            if normalized not in normalized_seen:
                normalized_seen.add(normalized)
                cleaned.append(clean_url)

        return cleaned

    def ingest_from_text(self, text: str, force: bool = False) -> list[IngestionResult]:
        """
        Parses all URLs from a text block and ingests them.
        """
        from urllib.parse import urlparse
        urls = self.extract_urls(text)
        results = []

        for url in urls:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()

            if "github.com" in domain:
                source_type = "github"
            elif "youtube.com" in domain or "youtu.be" in domain:
                source_type = "youtube"
            else:
                source_type = "web"

            results.append(self.ingest(source_type, url, force=force))

        return results

    # ---------------------------------------------------------
    # GITHUB
    # ---------------------------------------------------------

    def ingest_github(
        self,
        repo_url:  str,
        force:     bool = False,
    ) -> IngestionResult:
        """
        Ingest a GitHub repository.

        Parameters
        ----------
        repo_url : GitHub repo URL (https://github.com/owner/repo)
        force    : Re-ingest even if already in memory

        Returns
        -------
        IngestionResult
        """
        t0 = time.perf_counter()

        # Deduplication check (pre-fetch)
        if not force and self._tracker.has_been_ingested(repo_url):
            return IngestionResult(
                source_type = "github",
                source_url  = repo_url,
                skipped     = True,
                skip_reason = "Already ingested (pass force=True to re-ingest)",
                duration_ms = _ms(t0),
            )

        connector = self._get_github_connector()

        try:
            raw = connector.fetch_repo(repo_url)
        except Exception as e:
            return IngestionResult(
                source_type = "github",
                source_url  = repo_url,
                error       = f"Fetch failed: {e}",
                duration_ms = _ms(t0),
            )

        if "error" in raw:
            return IngestionResult(
                source_type = "github",
                source_url  = repo_url,
                error       = raw["error"],
                duration_ms = _ms(t0),
            )

        return self._run_pipeline("github", repo_url, raw, force, t0)

    # ---------------------------------------------------------
    # YOUTUBE
    # ---------------------------------------------------------

    def ingest_youtube(
        self,
        video_url: str,
        force:     bool = False,
    ) -> IngestionResult:
        """
        Ingest a YouTube video transcript and metadata.

        Parameters
        ----------
        video_url : YouTube video URL or 11-char video ID
        force     : Re-ingest even if already in memory
        """
        t0 = time.perf_counter()

        if not force and self._tracker.has_been_ingested(video_url):
            return IngestionResult(
                source_type = "youtube",
                source_url  = video_url,
                skipped     = True,
                skip_reason = "Already ingested",
                duration_ms = _ms(t0),
            )

        connector = self._get_youtube_connector()

        try:
            raw = connector.fetch_video(video_url)
        except Exception as e:
            return IngestionResult(
                source_type = "youtube",
                source_url  = video_url,
                error       = f"Fetch failed: {e}",
                duration_ms = _ms(t0),
            )

        if "error" in raw:
            return IngestionResult(
                source_type = "youtube",
                source_url  = video_url,
                error       = raw["error"],
                duration_ms = _ms(t0),
            )

        return self._run_pipeline("youtube", video_url, raw, force, t0)

    # ---------------------------------------------------------
    # WEB URL
    # ---------------------------------------------------------

    def ingest_url(
        self,
        url:   str,
        force: bool = False,
    ) -> IngestionResult:
        """
        Ingest a web page by URL.

        Parameters
        ----------
        url   : Full URL to fetch and ingest
        force : Re-ingest even if already in memory
        """
        t0 = time.perf_counter()

        if not force and self._tracker.has_been_ingested(url):
            return IngestionResult(
                source_type = "web",
                source_url  = url,
                skipped     = True,
                skip_reason = "Already ingested",
                duration_ms = _ms(t0),
            )

        connector = self._get_web_connector()

        try:
            raw = connector.fetch_url(url)
        except Exception as e:
            return IngestionResult(
                source_type = "web",
                source_url  = url,
                error       = f"Fetch failed: {e}",
                duration_ms = _ms(t0),
            )

        if "error" in raw:
            return IngestionResult(
                source_type = "web",
                source_url  = url,
                error       = raw["error"],
                duration_ms = _ms(t0),
            )

        return self._run_pipeline("web", url, raw, force, t0)

    # ---------------------------------------------------------
    # BROWSER HISTORY
    # ---------------------------------------------------------

    def ingest_browser_history(
        self,
        browser: str  = "",
        limit:   int  = 500,
        force:   bool = False,
    ) -> list:
        """
        Ingest local browser history entries.

        Parameters
        ----------
        browser : Specific browser ("chrome", "firefox", …) or "" for all
        limit   : Maximum entries to process
        force   : Re-ingest entries already in memory

        Returns
        -------
        List of IngestionResult (one per history entry)
        """
        connector = self._get_browser_connector()
        entries   = connector.read_history(browser=browser, limit=limit)

        results = []
        for entry in entries:
            result = self._ingest_browser_entry(
                entry.get("url", ""),
                raw=entry,
                force=force,
            )
            results.append(result)

        success_count = sum(1 for r in results if r.success)
        skipped_count = sum(1 for r in results if r.skipped)
        print(
            f"[KnowledgeIngestor] Browser history: "
            f"{success_count} ingested, {skipped_count} skipped, "
            f"{len(results) - success_count - skipped_count} failed"
        )

        return results

    def ingest_local(
        self,
        path: str,
        force: bool = False,
    ) -> IngestionResult:
        """
        Ingest a local file through the standard learning pipeline.
        """

        t0 = time.perf_counter()

        connector = self._get_local_connector()

        try:
            raw = connector.fetch_file(path)

        except Exception as e:
            return IngestionResult(
                source_type="local",
                source_url=str(path),
                error=f"Read failed: {e}",
                duration_ms=_ms(t0),
            )

        return self._run_pipeline(
            "local",
            str(path),
            raw,
            force,
            t0,
        )

    def _ingest_browser_entry(
        self,
        url:   str,
        raw:   dict = None,
        force: bool = False,
    ) -> IngestionResult:
        """
        Ingest a single browser history entry.
        """
        t0 = time.perf_counter()

        if not url:
            return IngestionResult(
                source_type="browser",
                error="Empty URL",
                duration_ms=_ms(t0),
            )

        if not force and self._tracker.has_been_ingested(url):
            return IngestionResult(
                source_type = "browser",
                source_url  = url,
                skipped     = True,
                skip_reason = "Already ingested",
                duration_ms = _ms(t0),
            )

        entry_raw = raw or {"url": url}
        return self._run_pipeline("browser", url, entry_raw, force, t0)

    # ---------------------------------------------------------
    # PIPELINE RUNNER
    # ---------------------------------------------------------

    def _run_pipeline(
        self,
        source_type: str,
        source_url:  str,
        raw:         dict,
        force:       bool,
        t0:          float = None,
    ) -> IngestionResult:
        """
        Normalize and index a raw content dict via LearningPipeline.

        This is the final shared step for all source types.
        """
        if t0 is None:
            t0 = time.perf_counter()

        try:
            result = self._pipeline.process(
                source_type = source_type,
                source_url  = source_url,
                raw         = raw,
                force       = force,
            )

            # Targeted semantic promotion is performed only for candidates
            # staged by this exact pipeline execution. The authoritative
            # MemoryHub remains the governance boundary; no global pending
            # learning scan is performed here.
            staged_ids = tuple(
                getattr(result, "semantic_staged_ids", ()) or ()
            )

            # Semantic candidates remain pending_review here.
            #
            # Approval is an explicit application-level governance action
            # and must never occur automatically as a side effect of
            # ingestion.
            result.duration_ms = _ms(t0)
            return result

        except Exception as e:
            print(f"[KnowledgeIngestor] Pipeline error [{source_type}]: {e}")
            return IngestionResult(
                source_type = source_type,
                source_url  = source_url,
                error       = str(e),
                duration_ms = _ms(t0),
            )

    # ---------------------------------------------------------
    # LAZY CONNECTOR ACCESSORS
    # ---------------------------------------------------------

    def _get_github_connector(self):
        if self._github_connector is None:
            from core.connectors.github_connector import GitHubConnector
            self._github_connector = GitHubConnector(token=self._github_token)
        return self._github_connector

    def _get_youtube_connector(self):
        if self._youtube_connector is None:
            from core.connectors.youtube_connector import YouTubeConnector
            self._youtube_connector = YouTubeConnector()
        return self._youtube_connector

    def _get_web_connector(self):
        if self._web_connector is None:
            from core.connectors.web_connector import WebConnector
            self._web_connector = WebConnector()
        return self._web_connector

    def _get_browser_connector(self):
        if self._browser_connector is None:
            from core.connectors.browser_connector import BrowserConnector
            self._browser_connector = BrowserConnector()
        return self._browser_connector

    def _get_local_connector(self):
        """
        Lazily create the LocalFileConnector.
        """

        if self._local_connector is None:
            from core.learning.connectors.local_file_connector import (
                LocalFileConnector,
            )

            self._local_connector = LocalFileConnector()

        return self._local_connector

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "tracker":  self._tracker.summary(),
            "pipeline": self._pipeline.summary(),
        }


# ---------------------------------------------------------------------------
# HELPER
# ---------------------------------------------------------------------------

def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)
