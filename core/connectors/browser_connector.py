"""
Nexora AI OS — Learning / BrowserConnector
===========================================
Ingests local browser history into the Nexora memory system.

What it ingests
---------------
* Visited URLs with titles and timestamps
* Visit frequency (count per URL)
* Domain-level browsing patterns
* Optionally: lightweight page snapshots via WebConnector

What it does NOT do
-------------------
* Does not transmit data anywhere — fully local
* Does not store passwords, cookies, or form data
* Does not read private browsing / incognito history
* Does not capture screenshots
* Does not access any browser profile files currently in use
  (reads from a copy/export to avoid file-lock conflicts)

Privacy design
--------------
The connector applies a configurable exclusion list to skip sensitive
domain categories (banking, medical, adult content, etc.) before any
data leaves the browser's SQLite file.  Exclusions happen at read time —
excluded entries never reach the ContentNormalizer or MemoryPipeline.

Supported browsers
------------------
* Chrome / Chromium / Brave  — SQLite at known OS paths
* Firefox                     — places.sqlite at known OS paths
* Safari (macOS only)         — History.db at known OS path
* Edge                        — Same SQLite format as Chrome

All browser databases are read-only (opened with immutable=1 URI flag)
so the connector never modifies the live browser profile.

Output
------
Returns a list of raw dicts, each matching ContentNormalizer.from_browser().
"""

from __future__ import annotations

import os
import platform

from config.platform_environment import (
    get_windows_local_app_data,
    get_windows_roaming_app_data,
)
import re
import shutil
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

# How many history entries to read per browser per call
_DEFAULT_LIMIT = 500

# Minimum visit count to include an entry (filter one-off mis-clicks)
_MIN_VISIT_COUNT = 1

# Domains to always exclude (privacy-safe defaults)
_DEFAULT_EXCLUDED_DOMAINS = {
    # Financial
    "bank", "bankofamerica", "chase", "wellsfargo", "citibank",
    "paypal", "venmo", "robinhood", "fidelity", "schwab",
    # Medical
    "mychart", "medlineplus", "webmd", "healthline",
    # Adult
    "pornhub", "xvideos", "onlyfans",
    # Auth / passwords
    "accounts.google", "login.", "signin.", "auth.", "sso.",
    "1password", "lastpass", "bitwarden",
    # Local
    "localhost", "127.0.0.1", "192.168.",
}

# URL schemes that are not useful for knowledge ingestion
_SKIP_SCHEMES = {"chrome-extension://", "about:", "chrome://",
                 "edge://", "moz-extension://", "file://"}


# ---------------------------------------------------------------------------
# OS-SPECIFIC BROWSER PROFILE PATHS
# ---------------------------------------------------------------------------

def _get_browser_paths() -> dict:
    """
    Return a dict mapping browser name → list of candidate profile paths.

    Paths are OS-specific.  Only existing paths are included.
    """
    system = platform.system()
    home   = os.path.expanduser("~")

    candidates: dict[str, list] = {}

    if system == "Darwin":   # macOS
        candidates = {
            "chrome": [
                os.path.join(
                    home,
                    "Library/Application Support/Google/Chrome/Default/History"
                ),
            ],
            "brave": [
                os.path.join(
                    home,
                    "Library/Application Support/BraveSoftware/Brave-Browser/Default/History"
                ),
            ],
            "edge": [
                os.path.join(
                    home,
                    "Library/Application Support/Microsoft Edge/Default/History"
                ),
            ],
            "firefox": [
                # Firefox profile dir varies — glob would be better
                os.path.join(home, "Library/Application Support/Firefox/Profiles"),
            ],
            "safari": [
                os.path.join(home, "Library/Safari/History.db"),
            ],
        }

    elif system == "Linux":
        candidates = {
            "chrome": [
                os.path.join(home, ".config/google-chrome/Default/History"),
                os.path.join(home, ".config/chromium/Default/History"),
            ],
            "brave": [
                os.path.join(
                    home,
                    ".config/BraveSoftware/Brave-Browser/Default/History"
                ),
            ],
            "edge": [
                os.path.join(
                    home,
                    ".config/microsoft-edge/Default/History"
                ),
            ],
            "firefox": [
                os.path.join(home, ".mozilla/firefox"),
            ],
        }

    elif system == "Windows":
        local = get_windows_local_app_data()
        roaming = get_windows_roaming_app_data()
        candidates = {
            "chrome": [
                os.path.join(
                    local,
                    r"Google\Chrome\User Data\Default\History"
                ),
            ],
            "brave": [
                os.path.join(
                    local,
                    r"BraveSoftware\Brave-Browser\User Data\Default\History"
                ),
            ],
            "edge": [
                os.path.join(
                    local,
                    r"Microsoft\Edge\User Data\Default\History"
                ),
            ],
            "firefox": [
                os.path.join(roaming, r"Mozilla\Firefox\Profiles"),
            ],
        }

    # Filter to paths that actually exist
    result = {}
    for browser, paths in candidates.items():
        existing = [p for p in paths if os.path.exists(p)]
        if existing:
            result[browser] = existing

    return result


# ---------------------------------------------------------------------------
# BROWSER CONNECTOR
# ---------------------------------------------------------------------------

class BrowserConnector:
    """
    Reads local browser history and prepares it for Nexora ingestion.

    Usage
    -----
        connector = BrowserConnector()

        # Read all detected browsers
        entries = connector.read_history(limit=200)

        # Read a specific browser
        entries = connector.read_history(browser="chrome", limit=100)

        # Each entry is a raw dict for ContentNormalizer.from_browser()
        for entry in entries:
            content = normalizer.from_browser(entry)
    """

    def __init__(
        self,
        excluded_domains: Optional[set] = None,
        min_visit_count:  int           = _MIN_VISIT_COUNT,
    ):
        self._excluded_domains = excluded_domains or _DEFAULT_EXCLUDED_DOMAINS
        self._min_visit_count  = min_visit_count
        self._browser_paths    = _get_browser_paths()

        print(
            "[BrowserConnector] Ready — "
            f"detected browsers: {list(self._browser_paths.keys()) or 'none'}"
        )

    # ---------------------------------------------------------
    # READ HISTORY
    # ---------------------------------------------------------

    def read_history(
        self,
        browser: str  = "",
        limit:   int  = _DEFAULT_LIMIT,
        since:   float = 0.0,
    ) -> list:
        """
        Read browser history entries.

        Parameters
        ----------
        browser : Specific browser name ("chrome", "firefox", etc.)
                  or "" to read all detected browsers.
        limit   : Maximum entries to return (applied per browser).
        since   : Unix timestamp — only entries after this time.

        Returns
        -------
        List of raw dicts for ContentNormalizer.from_browser().
        Empty list if no browser detected or history is empty.
        """
        if not self._browser_paths:
            print("[BrowserConnector] No browser history found on this system")
            return []

        entries = []

        browsers_to_read = (
            {browser: self._browser_paths[browser]}
            if browser and browser in self._browser_paths
            else self._browser_paths
        )

        for browser_name, paths in browsers_to_read.items():
            for path in paths:
                try:
                    batch = self._read_browser_file(
                        browser_name, path, limit, since
                    )
                    entries.extend(batch)
                    print(
                        f"[BrowserConnector] {browser_name}: "
                        f"{len(batch)} entries"
                    )
                except Exception as e:
                    print(
                        f"[BrowserConnector] Error reading {browser_name}: {e}"
                    )

        # Deduplicate by URL, keeping the most recent visit
        entries = self._deduplicate(entries)

        # Sort by visit time descending (most recent first)
        entries.sort(
            key=lambda x: x.get("visit_time_unix", 0),
            reverse=True,
        )

        return entries[:limit]

    # ---------------------------------------------------------
    # LOAD FROM EXPORT FILE
    # ---------------------------------------------------------

    def read_from_export(self, export_path: str) -> list:
        """
        Read history from a previously exported file.

        Supported export formats:
          - Chrome/Chromium SQLite history file (copy of History)
          - CSV export: columns url, title, visit_time (ISO or unix)
          - JSON export: list of {url, title, visit_time} dicts

        This method is the recommended workflow when direct DB access
        is blocked by file locks or permissions.

        Returns list of raw dicts for ContentNormalizer.from_browser().
        """
        if not os.path.exists(export_path):
            return []

        ext = os.path.splitext(export_path)[-1].lower()

        if ext == ".db" or ext == "":
            # Assume Chrome/Chromium SQLite format
            return self._read_chromium_sqlite(export_path, limit=10000)

        if ext == ".csv":
            return self._read_csv_export(export_path)

        if ext == ".json":
            return self._read_json_export(export_path)

        print(f"[BrowserConnector] Unsupported export format: {ext}")
        return []

    # ---------------------------------------------------------
    # BROWSER FILE DISPATCH
    # ---------------------------------------------------------

    def _read_browser_file(
        self,
        browser_name: str,
        path:         str,
        limit:        int,
        since:        float,
    ) -> list:
        """
        Dispatch to the correct reader based on browser name.
        """
        if browser_name in ("chrome", "brave", "edge"):
            return self._read_chromium_sqlite(path, limit, since)

        if browser_name == "firefox":
            return self._read_firefox_dir(path, limit, since)

        if browser_name == "safari":
            return self._read_safari_sqlite(path, limit, since)

        return []

    # ---------------------------------------------------------
    # CHROMIUM READER (Chrome / Brave / Edge)
    # ---------------------------------------------------------

    def _read_chromium_sqlite(
        self,
        db_path: str,
        limit:   int   = _DEFAULT_LIMIT,
        since:   float = 0.0,
    ) -> list:
        """
        Read Chrome/Chromium/Edge/Brave history from their SQLite History file.

        Schema (relevant columns):
          urls:  id, url, title, visit_count, typed_count, last_visit_time
          visits: id, url (FK), visit_time

        Chromium timestamps are microseconds since 1601-01-01 (Windows epoch).
        We convert to Unix timestamps for consistency.
        """
        # Copy to a temp file to avoid lock conflicts with the live browser
        entries = []

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            shutil.copy2(db_path, tmp_path)
            conn = sqlite3.connect(f"file:{tmp_path}?immutable=1", uri=True)

            # 11644473600 seconds offset between Windows epoch and Unix epoch
            _WINDOWS_EPOCH_OFFSET = 11644473600

            since_chromium = int((since + _WINDOWS_EPOCH_OFFSET) * 1_000_000)

            rows = conn.execute(
                """
                SELECT u.url, u.title, u.visit_count,
                       u.typed_count, u.last_visit_time
                FROM   urls u
                WHERE  u.visit_count >= ?
                  AND  u.last_visit_time >= ?
                ORDER  BY u.last_visit_time DESC
                LIMIT  ?
                """,
                (self._min_visit_count, since_chromium, limit),
            ).fetchall()

            conn.close()

            for url, title, visit_count, typed_count, last_visit_time in rows:

                if not url:
                    continue

                if self._is_excluded(url):
                    continue

                # Convert Chromium timestamp to Unix
                unix_ts = (
                    (last_visit_time / 1_000_000) - _WINDOWS_EPOCH_OFFSET
                    if last_visit_time > 0
                    else 0.0
                )

                domain = self._extract_domain(url)

                entries.append({
                    "url":             url,
                    "title":           title or "",
                    "visit_count":     visit_count,
                    "typed_count":     typed_count,
                    "visit_time":      self._unix_to_iso(unix_ts),
                    "visit_time_unix": unix_ts,
                    "domain":          domain,
                    "page_snapshot":   "",   # Not captured at this stage
                })

        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

        return entries

    # ---------------------------------------------------------
    # FIREFOX READER
    # ---------------------------------------------------------

    def _read_firefox_dir(
        self,
        profiles_dir: str,
        limit:        int   = _DEFAULT_LIMIT,
        since:        float = 0.0,
    ) -> list:
        """
        Find the most recently modified Firefox places.sqlite and read it.
        Firefox stores history in moz_places / moz_historyvisits tables.
        """
        import glob

        places_files = glob.glob(
            os.path.join(profiles_dir, "**", "places.sqlite"),
            recursive=True,
        )

        if not places_files:
            return []

        # Use the most recently modified profile
        places_files.sort(key=os.path.getmtime, reverse=True)
        db_path = places_files[0]

        entries = []

        with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            shutil.copy2(db_path, tmp_path)
            conn = sqlite3.connect(f"file:{tmp_path}?immutable=1", uri=True)

            # Firefox timestamps: microseconds since Unix epoch
            since_us = int(since * 1_000_000)

            rows = conn.execute(
                """
                SELECT p.url, p.title, p.visit_count,
                       p.typed, p.last_visit_date
                FROM   moz_places p
                WHERE  p.visit_count >= ?
                  AND  (p.last_visit_date IS NULL OR p.last_visit_date >= ?)
                ORDER  BY p.last_visit_date DESC
                LIMIT  ?
                """,
                (self._min_visit_count, since_us, limit),
            ).fetchall()

            conn.close()

            for url, title, visit_count, typed, last_visit_date in rows:

                if not url:
                    continue

                if self._is_excluded(url):
                    continue

                unix_ts = (
                    (last_visit_date / 1_000_000)
                    if last_visit_date
                    else 0.0
                )

                domain = self._extract_domain(url)

                entries.append({
                    "url":             url,
                    "title":           title or "",
                    "visit_count":     visit_count,
                    "typed_count":     typed or 0,
                    "visit_time":      self._unix_to_iso(unix_ts),
                    "visit_time_unix": unix_ts,
                    "domain":          domain,
                    "page_snapshot":   "",
                })

        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

        return entries

    # ---------------------------------------------------------
    # SAFARI READER (macOS)
    # ---------------------------------------------------------

    def _read_safari_sqlite(
        self,
        db_path: str,
        limit:   int   = _DEFAULT_LIMIT,
        since:   float = 0.0,
    ) -> list:
        """
        Read Safari history from History.db.
        Table: history_visits JOIN history_items.
        Safari timestamps: seconds since 2001-01-01 (CoreData epoch).
        """
        _CORE_DATA_EPOCH = 978307200  # 2001-01-01 00:00:00 UTC as Unix timestamp

        entries = []

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            shutil.copy2(db_path, tmp_path)
            conn = sqlite3.connect(f"file:{tmp_path}?immutable=1", uri=True)

            since_cd = since - _CORE_DATA_EPOCH

            rows = conn.execute(
                """
                SELECT i.url, v.title, i.visit_count,
                       v.visit_time
                FROM   history_visits v
                JOIN   history_items  i ON v.history_item = i.id
                WHERE  i.visit_count >= ?
                  AND  v.visit_time   >= ?
                ORDER  BY v.visit_time DESC
                LIMIT  ?
                """,
                (self._min_visit_count, since_cd, limit),
            ).fetchall()

            conn.close()

            for url, title, visit_count, visit_time in rows:

                if not url or self._is_excluded(url):
                    continue

                unix_ts = visit_time + _CORE_DATA_EPOCH

                entries.append({
                    "url":             url,
                    "title":           title or "",
                    "visit_count":     visit_count,
                    "typed_count":     0,
                    "visit_time":      self._unix_to_iso(unix_ts),
                    "visit_time_unix": unix_ts,
                    "domain":          self._extract_domain(url),
                    "page_snapshot":   "",
                })

        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

        return entries

    # ---------------------------------------------------------
    # EXPORT READERS
    # ---------------------------------------------------------

    def _read_csv_export(self, path: str) -> list:
        """Read a CSV export with columns: url, title, visit_time."""
        import csv

        entries = []
        try:
            with open(path, newline="", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    url = row.get("url", "").strip()
                    if not url or self._is_excluded(url):
                        continue
                    entries.append({
                        "url":             url,
                        "title":           row.get("title", ""),
                        "visit_count":     int(row.get("visit_count", 1)),
                        "typed_count":     0,
                        "visit_time":      row.get("visit_time", ""),
                        "visit_time_unix": 0.0,
                        "domain":          self._extract_domain(url),
                        "page_snapshot":   "",
                    })
        except Exception as e:
            print(f"[BrowserConnector] CSV read error: {e}")

        return entries

    def _read_json_export(self, path: str) -> list:
        """Read a JSON array export."""
        import json

        entries = []
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                data = json.load(f)

            for item in data:
                url = item.get("url", "").strip()
                if not url or self._is_excluded(url):
                    continue
                entries.append({
                    "url":             url,
                    "title":           item.get("title", ""),
                    "visit_count":     item.get("visit_count", 1),
                    "typed_count":     item.get("typed_count", 0),
                    "visit_time":      item.get("visit_time", ""),
                    "visit_time_unix": item.get("visit_time_unix", 0.0),
                    "domain":          self._extract_domain(url),
                    "page_snapshot":   item.get("page_snapshot", ""),
                })

        except Exception as e:
            print(f"[BrowserConnector] JSON read error: {e}")

        return entries

    # ---------------------------------------------------------
    # PRIVACY HELPERS
    # ---------------------------------------------------------

    def _is_excluded(self, url: str) -> bool:
        """
        Return True if this URL should be excluded from ingestion.

        Checks:
          1. URL scheme is non-HTTP (chrome-extension://, about:, etc.)
          2. Domain matches any excluded domain pattern
        """
        # Skip non-HTTP schemes
        for scheme in _SKIP_SCHEMES:
            if url.startswith(scheme):
                return True

        domain = self._extract_domain(url).lower()

        for excluded in self._excluded_domains:
            if excluded in domain:
                return True

        return False

    def add_excluded_domain(self, domain: str):
        """Add a domain to the exclusion list at runtime."""
        self._excluded_domains.add(domain.lower())

    def remove_excluded_domain(self, domain: str):
        """Remove a domain from the exclusion list at runtime."""
        self._excluded_domains.discard(domain.lower())

    # ---------------------------------------------------------
    # UTILITIES
    # ---------------------------------------------------------

    def _extract_domain(self, url: str) -> str:
        """Extract domain from a URL string."""
        try:
            import urllib.parse
            return urllib.parse.urlparse(url).netloc.lower()
        except Exception:
            return ""

    def _unix_to_iso(self, unix_ts: float) -> str:
        """Convert Unix timestamp to ISO-8601 string."""
        if not unix_ts:
            return ""
        try:
            return datetime.fromtimestamp(
                unix_ts, tz=timezone.utc
            ).isoformat()
        except Exception:
            return ""

    def _deduplicate(self, entries: list) -> list:
        """
        Deduplicate entries by URL, keeping the one with highest visit_count.
        """
        seen: dict[str, dict] = {}
        for entry in entries:
            url = entry.get("url", "")
            if url not in seen:
                seen[url] = entry
            else:
                if entry.get("visit_count", 0) > seen[url].get("visit_count", 0):
                    seen[url] = entry

        return list(seen.values())

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "detected_browsers":   list(self._browser_paths.keys()),
            "excluded_domain_count": len(self._excluded_domains),
            "min_visit_count":     self._min_visit_count,
        }
