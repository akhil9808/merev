"""
Nexora AI OS — Learning / GitHubConnector
==========================================
Ingests GitHub repositories into the Nexora memory system.

What it ingests
---------------
* Repository metadata (name, description, topics, stars, language, etc.)
* README.md content (primary knowledge signal)
* Source code files (filtered by extension and size policy)
* File tree (path inventory for future commit-level learning)

What it does NOT do
-------------------
* Does not require a GitHub token for public repos (unauthenticated API
  is rate-limited to 60 req/hour — sufficient for personal use).
* Does not use the GitHub GraphQL API (REST only — simpler, more stable).
* Does not pull git history or diffs (stub hooks are present for future work).
* Does not write to the file system (in-memory processing only).

Authentication (optional)
--------------------------
Pass a GitHub Personal Access Token via the `token` constructor argument
or the GITHUB_TOKEN environment variable.  Authenticated requests get
5,000 req/hour.

Rate limiting
-------------
The connector respects GitHub's Retry-After header and implements
simple exponential back-off.  All HTTP errors are caught and surfaced
as structured error dicts — they never propagate to the caller.

Output
------
Returns a raw dict matching the ContentNormalizer.from_github() schema.
Pass it to ContentNormalizer → LearningPipeline → KnowledgeIngestor.
"""

from __future__ import annotations
from config import get_github_token

import base64
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

import json


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

_GITHUB_API  = "https://api.github.com"
_DEFAULT_TOKEN = (get_github_token() or "")

# Code file extensions to ingest (text-representable source files only)
_CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".kt", ".go",
    ".rs", ".c", ".cpp", ".h", ".cs", ".rb", ".php", ".swift",
    ".sh", ".bash", ".zsh", ".fish", ".yaml", ".yml", ".toml",
    ".json", ".md", ".rst", ".txt", ".env.example",
}

# Maximum size of a single code file to ingest (bytes)
_MAX_FILE_BYTES = 100_000   # 100 KB

# Maximum number of code files to ingest per repository
_MAX_CODE_FILES = 50

# Directories to skip (binary-heavy, not useful for knowledge)
_SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", "dist", "build",
    ".next", "vendor", "venv", ".venv", "target", "out",
    ".mypy_cache", ".pytest_cache", "coverage",
}


# ---------------------------------------------------------------------------
# GITHUB CONNECTOR
# ---------------------------------------------------------------------------

class GitHubConnector:
    """
    Fetches and normalizes GitHub repository content for Nexora ingestion.

    Usage
    -----
        connector = GitHubConnector(token="ghp_xxx")   # optional token

        # From a repo URL
        raw = connector.fetch_repo("https://github.com/owner/repo")

        # From owner + repo name
        raw = connector.fetch_repo_by_name("owner", "repo")

        # Pass raw to ContentNormalizer
        content = normalizer.from_github(raw)
    """

    def __init__(self, token: str = _DEFAULT_TOKEN):

        self._token = token.strip() if token else ""

        print(
            "[GitHubConnector] Ready"
            + (" (authenticated)" if self._token else " (unauthenticated)")
        )

    # ---------------------------------------------------------
    # FETCH REPO (from URL)
    # ---------------------------------------------------------

    def fetch_repo(self, repo_url: str) -> dict:
        """
        Fetch a repository from its GitHub URL.

        Accepts formats:
            https://github.com/owner/repo
            https://github.com/owner/repo.git
            github.com/owner/repo

        Returns a raw dict for ContentNormalizer.from_github().
        On error returns a dict with an "error" key.
        """
        owner, repo = self._parse_repo_url(repo_url)

        if not owner or not repo:
            return {"error": f"Cannot parse repo URL: {repo_url}"}

        return self.fetch_repo_by_name(owner, repo)

    # ---------------------------------------------------------
    # FETCH REPO (by name)
    # ---------------------------------------------------------

    def fetch_repo_by_name(self, owner: str, repo: str) -> dict:
        """
        Fetch a repository by owner and repo name.

        Pipeline:
          1. Fetch repo metadata  (GET /repos/{owner}/{repo})
          2. Fetch README content (GET /repos/{owner}/{repo}/readme)
          3. Fetch file tree      (GET /repos/{owner}/{repo}/git/trees/HEAD?recursive=1)
          4. Fetch selected code files

        Returns raw dict for ContentNormalizer.from_github().
        """
        print(f"[GitHubConnector] Fetching: {owner}/{repo}")

        # ── Step 1: Repository metadata ───────────────────────────────
        meta_url = f"{_GITHUB_API}/repos/{owner}/{repo}"
        meta     = self._get_json(meta_url)

        if "error" in meta:
            return meta

        # ── Step 2: README ────────────────────────────────────────────
        readme_text = self._fetch_readme(owner, repo)

        # ── Step 3: File tree ─────────────────────────────────────────
        branch     = meta.get("default_branch", "main")
        file_paths = self._fetch_file_tree(owner, repo, branch)

        # ── Step 4: Code files ────────────────────────────────────────
        code_snippets = self._fetch_code_files(owner, repo, branch, file_paths)

        # ── Assemble raw dict ─────────────────────────────────────────
        topics = meta.get("topics", []) or []

        raw = {
            "repo_name":      meta.get("full_name", f"{owner}/{repo}"),
            "repo_url":       meta.get("html_url", ""),
            "owner":          owner,
            "description":    meta.get("description", "") or "",
            "readme_text":    readme_text,
            "code_snippets":  code_snippets,
            "topics":         topics,
            "language":       meta.get("language", "") or "",
            "stars":          meta.get("stargazers_count", 0),
            "forks":          meta.get("forks_count", 0),
            "default_branch": branch,
            "pushed_at":      meta.get("pushed_at", "") or "",
            "file_paths":     file_paths[:200],   # Cap to avoid huge metadata
            "license":        (meta.get("license") or {}).get("spdx_id", ""),
            "open_issues":    meta.get("open_issues_count", 0),
            "watchers":       meta.get("watchers_count", 0),
        }

        print(
            f"[GitHubConnector] Fetched {owner}/{repo} — "
            f"{len(code_snippets)} code files, "
            f"README: {'yes' if readme_text else 'no'}"
        )

        return raw

    # ---------------------------------------------------------
    # FETCH README
    # ---------------------------------------------------------

    def _fetch_readme(self, owner: str, repo: str) -> str:
        """
        Fetch and decode the repository README.
        Returns plain text or "" on failure.
        GitHub returns README as base64-encoded content.
        """
        url  = f"{_GITHUB_API}/repos/{owner}/{repo}/readme"
        data = self._get_json(url)

        if "error" in data:
            return ""

        encoded = data.get("content", "")
        if not encoded:
            return ""

        try:
            return base64.b64decode(encoded).decode("utf-8", errors="replace")
        except Exception:
            return ""

    # ---------------------------------------------------------
    # FETCH FILE TREE
    # ---------------------------------------------------------

    def _fetch_file_tree(
        self,
        owner:  str,
        repo:   str,
        branch: str,
    ) -> list:
        """
        Fetch the full recursive file tree for a repository.
        Returns a list of file path strings.
        """
        url  = (
            f"{_GITHUB_API}/repos/{owner}/{repo}/git/trees/{branch}"
            f"?recursive=1"
        )
        data = self._get_json(url)

        if "error" in data or "tree" not in data:
            return []

        paths = []
        for item in data.get("tree", []):
            if item.get("type") == "blob":
                paths.append(item.get("path", ""))

        return [p for p in paths if p]

    # ---------------------------------------------------------
    # FETCH CODE FILES
    # ---------------------------------------------------------

    def _fetch_code_files(
        self,
        owner:      str,
        repo:       str,
        branch:     str,
        file_paths: list,
    ) -> list:
        """
        Fetch the content of selected code files.

        Selection policy:
          1. Skip files in excluded directories
          2. Skip files with non-code extensions
          3. Prioritise root-level and shallower files
          4. Cap at _MAX_CODE_FILES files

        Returns list of {"path": str, "content": str} dicts.
        """
        eligible = []

        for path in file_paths:
            # Skip excluded directories
            parts = path.split("/")
            if any(part in _SKIP_DIRS for part in parts[:-1]):
                continue

            # Skip files without code extensions
            _, ext = os.path.splitext(path)
            if ext.lower() not in _CODE_EXTENSIONS:
                continue

            depth = len(parts)
            eligible.append((depth, path))

        # Sort by depth (shallow first) then alphabetically
        eligible.sort(key=lambda x: (x[0], x[1]))

        snippets = []
        for _depth, path in eligible[:_MAX_CODE_FILES]:
            content = self._fetch_file_content(owner, repo, branch, path)
            if content:
                snippets.append({"path": path, "content": content})

        return snippets

    # ---------------------------------------------------------
    # FETCH SINGLE FILE CONTENT
    # ---------------------------------------------------------

    def _fetch_file_content(
        self,
        owner:  str,
        repo:   str,
        branch: str,
        path:   str,
    ) -> str:
        """
        Fetch the decoded text content of a single file.
        Returns "" if the file is too large, binary, or on error.

        Uses the raw.githubusercontent.com CDN — faster than the API
        for file content and doesn't consume API rate limit.
        """
        raw_url = (
            f"https://raw.githubusercontent.com/"
            f"{owner}/{repo}/{branch}/{path}"
        )

        try:
            req  = self._build_request(raw_url)
            resp = urllib.request.urlopen(req, timeout=10)
            data = resp.read(_MAX_FILE_BYTES + 1)

            if len(data) > _MAX_FILE_BYTES:
                return ""   # Skip oversized files

            return data.decode("utf-8", errors="replace")

        except Exception:
            return ""

    # ---------------------------------------------------------
    # HTTP HELPERS
    # ---------------------------------------------------------

    def _get_json(self, url: str, retries: int = 3) -> dict:
        """
        HTTP GET → parsed JSON dict.  Retries on 429 / 5xx with back-off.
        Always returns a dict — on error includes an "error" key.
        """
        for attempt in range(retries):

            try:
                req  = self._build_request(url)
                resp = urllib.request.urlopen(req, timeout=15)
                body = resp.read().decode("utf-8", errors="replace")
                return json.loads(body)

            except urllib.error.HTTPError as e:

                if e.code == 404:
                    return {"error": f"Not found: {url}"}

                if e.code == 403 or e.code == 429:
                    # Rate limited — respect Retry-After header
                    retry_after = int(e.headers.get("Retry-After", 30))
                    print(
                        f"[GitHubConnector] Rate limited. "
                        f"Waiting {retry_after}s …"
                    )
                    time.sleep(retry_after)
                    continue

                return {"error": f"HTTP {e.code}: {url}"}

            except Exception as exc:
                wait = 2 ** attempt
                if attempt < retries - 1:
                    time.sleep(wait)
                else:
                    return {"error": str(exc)}

        return {"error": f"Max retries exceeded: {url}"}

    def _build_request(self, url: str) -> urllib.request.Request:
        """Build an urllib Request with optional auth headers."""
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "Nexora-AI-OS/1.0",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"

        return urllib.request.Request(url, headers=headers)

    # ---------------------------------------------------------
    # URL PARSER
    # ---------------------------------------------------------

    def _parse_repo_url(self, url: str) -> tuple:
        """
        Parse a GitHub URL into (owner, repo) tuple.
        Returns ("", "") on failure.
        """
        # Normalise: strip protocol + trailing .git
        url = url.strip().rstrip("/")
        url = url.replace("https://", "").replace("http://", "")
        if url.startswith("github.com/"):
            url = url[len("github.com/"):]
        # Remove only one literal ".git" suffix.
        # Repository names such as "git" must remain unchanged.
        if url.endswith(".git"):
            url = url[:-4]

        parts = url.split("/")
        if len(parts) >= 2:
            return parts[0], parts[1]

        return "", ""

    # ---------------------------------------------------------
    # FUTURE: COMMIT LEARNING (stub)
    # ---------------------------------------------------------

    def fetch_readme(self, owner, repo):
        """Fetch repository README through the canonical GitHub connector."""
        return self._fetch_readme(owner, repo)

    def fetch_file(self, owner, repo, file_path):
        """Fetch one repository file through the canonical GitHub connector."""
        api_url = (
            f"{_GITHUB_API}/repos/{owner}/{repo}/contents/{file_path}"
        )

        data = self._get_json(api_url)

        if not isinstance(data, dict):
            return ""

        if data.get("error"):
            return ""

        if data.get("type") != "file":
            return ""

        content = data.get("content")

        if isinstance(content, str) and content.strip():
            try:
                return base64.b64decode(
                    content,
                    validate=False,
                ).decode(
                    "utf-8",
                    errors="replace",
                )
            except Exception:
                pass

        download_url = data.get("download_url")

        if not download_url:
            return ""

        try:
            request = self._build_request(download_url)
            with urllib.request.urlopen(
                request,
                timeout=10,
            ) as response:
                return response.read(
                    _MAX_FILE_BYTES + 1
                ).decode(
                    "utf-8",
                    errors="replace",
                )[:_MAX_FILE_BYTES]
        except Exception:
            return ""

    def fetch_folder(self, owner, repo, folder_name):
        """Fetch a bounded folder snapshot through the canonical connector."""
        api_url = (
            f"{_GITHUB_API}/repos/{owner}/{repo}/contents/{folder_name}"
        )

        entries = self._get_json(api_url)

        if not isinstance(entries, list):
            return ""

        allowed_extensions = {
            ".py",
            ".js",
            ".ts",
            ".tsx",
            ".jsx",
            ".java",
            ".kt",
            ".go",
            ".rs",
            ".cpp",
            ".c",
            ".h",
            ".hpp",
            ".cs",
            ".rb",
            ".php",
            ".swift",
            ".md",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
        }

        summaries = []

        for entry in entries[:5]:
            if not isinstance(entry, dict):
                continue

            entry_type = entry.get("type")
            entry_path = str(entry.get("path", "") or "")

            if entry_type == "dir":
                sub_url = (
                    f"{_GITHUB_API}/repos/{owner}/{repo}/contents/"
                    f"{entry_path}"
                )

                sub_entries = self._get_json(sub_url)

                if not isinstance(sub_entries, list):
                    continue

                for sub_entry in sub_entries[:3]:
                    if not isinstance(sub_entry, dict):
                        continue

                    if sub_entry.get("type") != "file":
                        continue

                    sub_path = str(
                        sub_entry.get("path", "") or ""
                    )

                    suffix = Path(sub_path).suffix.lower()

                    if suffix not in allowed_extensions:
                        continue

                    size = sub_entry.get("size", 0)

                    if isinstance(size, int) and size > 150000:
                        continue

                    content = self.fetch_file(
                        owner,
                        repo,
                        sub_path,
                    )

                    if content:
                        summaries.append(
                            f"\nFile: {sub_path}\n"
                            f"{content[:2000]}"
                        )

            elif entry_type == "file":
                suffix = Path(entry_path).suffix.lower()

                if suffix not in allowed_extensions:
                    continue

                size = entry.get("size", 0)

                if isinstance(size, int) and size > 150000:
                    continue

                content = self.fetch_file(
                    owner,
                    repo,
                    entry_path,
                )

                if content:
                    summaries.append(
                        f"\nFile: {entry_path}\n"
                        f"{content[:2000]}"
                    )

        return "\n".join(summaries)

    def fetch_recent_commits(
        self,
        owner:  str,
        repo:   str,
        branch: str = "main",
        limit:  int = 20,
    ) -> list:
        """
        Stub for future commit-level learning.

        Returns a list of commit metadata dicts.  Commit diffs are not
        fetched here — use fetch_commit_diff(sha) for individual diffs.

        Not yet integrated into LearningPipeline.
        """
        url  = (
            f"{_GITHUB_API}/repos/{owner}/{repo}/commits"
            f"?sha={branch}&per_page={limit}"
        )
        data = self._get_json(url)

        if isinstance(data, list):
            return [
                {
                    "sha":     c.get("sha", ""),
                    "message": (c.get("commit") or {}).get("message", ""),
                    "author":  (
                        (c.get("commit") or {})
                        .get("author", {})
                        .get("name", "")
                    ),
                    "date":    (
                        (c.get("commit") or {})
                        .get("author", {})
                        .get("date", "")
                    ),
                }
                for c in data
            ]

        return []

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:
        return {
            "api_base":       _GITHUB_API,
            "authenticated":  bool(self._token),
            "max_code_files": _MAX_CODE_FILES,
            "max_file_bytes": _MAX_FILE_BYTES,
        }
