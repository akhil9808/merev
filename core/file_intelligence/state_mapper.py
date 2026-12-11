"""
Nexora AI OS — FileIntelligence / StateMapper
=============================================
Bridges the File Intelligence layer to Nexora's StateManager and MemoryHub.

Responsibilities:
  - Record file analysis/organization results into StateManager
  - Bind files to active sessions and projects in MemoryHub
  - Provide file→context lookups (what project does this file belong to?)
  - Track work session continuity (which files were touched today?)
  - Surface "resume context" — reconstruct what the user was working on

This is the intelligence layer's integration seam with the rest of Nexora.
Without StateMapper, file intelligence is isolated.
With StateMapper, every file event enriches Nexora's understanding of
what the user is doing, has done, and is likely to do next.

Integration:
  - Called by Organizer after every successful file operation
  - Called by FileAnalyzer after analysis completes
  - Reads from StateManager to provide project context to Analyzer
  - Writes to MemoryHub._PersonalStore under "projects" and "_file_index"
"""

from config import get_data_dir
import json
import os
import time
from dataclasses import dataclass, field
from typing import Optional

FILE_INDEX_PATH = os.path.join(
    str(get_data_dir()),
    "file_index.json"
)

SESSION_LOG_PATH = os.path.join(
    str(get_data_dir()),
    "session_file_log.json"
)

PROJECT_MAP_PATH = os.path.join(
    str(get_data_dir()),
    "project_file_map.json"
)

INDEX_MAX_FILES = 50_000


# ---------------------------------------------------------------------------
# FILE INDEX RECORD
# ---------------------------------------------------------------------------

@dataclass
class FileIndexRecord:
    """Compact record for fast in-memory file lookups."""
    file_path: str
    file_name: str
    category: str
    title: str
    tags: list
    project: str = ""
    template_id: str = ""
    confidence: float = 0.0
    last_seen: str = field(
        default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S")
    )
    organized: bool = False
    organized_to: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict) -> "FileIndexRecord":
        known = set(cls.__dataclass_fields__)  # noqa
        return cls(**{k: v for k, v in d.items() if k in known})


# ---------------------------------------------------------------------------
# PERSISTENT FILE INDEX
# ---------------------------------------------------------------------------

class FileIndexStore:
    """
    Persistent flat-file index of all files Nexora has seen.
    Provides fast lookup without re-analyzing files.
    Stored to data/file_index.json.
    """

    def __init__(self, path: str = FILE_INDEX_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._index: dict[str, FileIndexRecord] = self._load()

    def _load(self) -> dict:
        if not os.path.exists(self._path):
            return {}
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return {
                path: FileIndexRecord.from_dict(rec)
                for path, rec in raw.items()
            }
        except Exception as e:
            print(f"[FileIndexStore] Load failed: {e}")
            return {}

    def _save(self):
        try:
            # Trim to max
            if len(self._index) > INDEX_MAX_FILES:
                # Remove oldest entries by last_seen
                sorted_entries = sorted(
                    self._index.items(),
                    key=lambda x: x[1].last_seen
                )
                self._index = dict(sorted_entries[-INDEX_MAX_FILES:])
            raw = {path: rec.to_dict() for path, rec in self._index.items()}
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(raw, f, indent=2)
        except Exception as e:
            print(f"[FileIndexStore] Save failed: {e}")

    def upsert(self, record: FileIndexRecord):
        """Add or update a file record."""
        record.last_seen = time.strftime("%Y-%m-%dT%H:%M:%S")
        norm = os.path.normpath(record.file_path)
        self._index[norm] = record
        self._save()

    def get(self, file_path: str) -> Optional[FileIndexRecord]:
        return self._index.get(os.path.normpath(file_path))

    def search(self, query: str, max_results: int = 10) -> list[FileIndexRecord]:
        """Simple token overlap search across title, tags, category."""
        q_tokens = set(query.lower().split())
        scored = []
        for rec in self._index.values():
            searchable = set(
                (rec.title + " " + rec.category + " " + " ".join(rec.tags)).lower().split()
            )
            overlap = len(q_tokens & searchable)
            if overlap > 0:
                scored.append((overlap, rec))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in scored[:max_results]]

    def list_by_project(self, project: str) -> list[FileIndexRecord]:
        return [r for r in self._index.values()
                if r.project.lower() == project.lower()]

    def list_by_category(self, category: str) -> list[FileIndexRecord]:
        return [r for r in self._index.values()
                if r.category.lower() == category.lower()]

    def list_recent(self, n: int = 20) -> list[FileIndexRecord]:
        sorted_recs = sorted(
            self._index.values(),
            key=lambda r: r.last_seen,
            reverse=True
        )
        return sorted_recs[:n]

    def count(self) -> int:
        return len(self._index)

    def stats(self) -> dict:
        from collections import Counter
        cats = Counter(r.category for r in self._index.values())
        projs = Counter(r.project for r in self._index.values() if r.project)
        return {
            "total_files": len(self._index),
            "by_category": dict(cats.most_common(10)),
            "by_project": dict(projs.most_common(10)),
        }


# ---------------------------------------------------------------------------
# SESSION FILE LOG
# ---------------------------------------------------------------------------

class _SessionFileLog:
    """Tracks which files were touched in the current session."""

    def __init__(self, path: str = SESSION_LOG_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._session_id = time.strftime("%Y%m%d_%H%M%S")
        self._events: list = []

    def record(self, event_type: str, file_path: str, metadata: dict = None):
        self._events.append({
            "session_id": self._session_id,
            "event_type": event_type,
            "file_path": file_path,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "metadata": metadata or {},
        })
        self._flush()

    def _flush(self):
        try:
            existing = []
            if os.path.exists(self._path):
                with open(self._path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            # Keep last 7 days worth
            combined = existing + self._events
            if len(combined) > 10_000:
                combined = combined[-10_000:]
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(combined, f, indent=2)
        except Exception:
            pass

    def current_session_files(self) -> list[str]:
        return [e["file_path"] for e in self._events]


# ---------------------------------------------------------------------------
# PROJECT FILE MAP
# ---------------------------------------------------------------------------

class _ProjectFileMap:
    """Maps project names to sets of associated file paths."""

    def __init__(self, path: str = PROJECT_MAP_PATH):
        self._path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._map: dict[str, list] = self._load()

    def _load(self) -> dict:
        if not os.path.exists(self._path):
            return {}
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save(self):
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._map, f, indent=2)
        except Exception:
            pass

    def add_file(self, project: str, file_path: str):
        if project not in self._map:
            self._map[project] = []
        norm = os.path.normpath(file_path)
        if norm not in self._map[project]:
            self._map[project].append(norm)
            self._save()

    def get_files(self, project: str) -> list:
        return self._map.get(project, [])

    def list_projects(self) -> list:
        return sorted(self._map.keys())

    def find_project(self, file_path: str) -> str:
        norm = os.path.normpath(file_path)
        for project, files in self._map.items():
            if norm in files:
                return project
        return ""


# ---------------------------------------------------------------------------
# MAIN STATE MAPPER
# ---------------------------------------------------------------------------

class StateMapper:
    """
    Primary integration bridge between file intelligence and Nexora state.

    Called after every analysis and organization event to:
      1. Record in FileIndexStore (persistent file index)
      2. Bind to project in ProjectFileMap
      3. Log to session file log
      4. Update MemoryHub personal store (optional — if memory_hub provided)
    """

    def __init__(self, memory_hub=None, state_manager=None):
        self._file_index = FileIndexStore()
        self._session_log = _SessionFileLog()
        self._project_map = _ProjectFileMap()
        self._memory_hub = memory_hub      # Optional MemoryHub reference
        self._state_manager = state_manager   # Optional StateManager reference

    # ------------------------------------------------------------------
    # RECORD ANALYSIS
    # ------------------------------------------------------------------

    def record_analysis(self, analysis) -> FileIndexRecord:
        """
        Record a FileAnalysisResult in the file index.
        Returns the created/updated FileIndexRecord.
        """
        meta = analysis.file_metadata

        record = FileIndexRecord(
            file_path=meta.file_path if meta else "",
            file_name=meta.file_name if meta else "",
            category=analysis.category or "unknown",
            title=analysis.title or "",
            tags=analysis.tags or [],
            project=analysis.project_context or "",
            template_id=analysis.selected_template_id or "",
            confidence=analysis.confidence,
        )

        if record.file_path:
            self._file_index.upsert(record)
            self._session_log.record("analyzed", record.file_path, {
                "category": record.category,
                "confidence": record.confidence,
            })

        # If there's an active project context, bind the file to it
        if analysis.project_context and record.file_path:
            self._project_map.add_file(analysis.project_context, record.file_path)

        # Optionally push to MemoryHub vector store for semantic recall
        if self._memory_hub and analysis.title and analysis.summary:
            try:
                self._memory_hub.store(
                    f"{analysis.title}: {analysis.summary}",
                    {
                        "type": "file",
                        "file_path": record.file_path,
                        "category": record.category,
                    }
                )
            except Exception:
                pass

        return record

    # ------------------------------------------------------------------
    # RECORD ORGANIZATION
    # ------------------------------------------------------------------

    def record_organization(self, result, analysis=None):
        """
        Record a successful file organization in the index.
        Updates the record with organized=True and new path.
        """
        if not result.success or not result.was_moved:
            return

        # Update existing index record
        existing = self._file_index.get(result.original_path)
        if existing:
            existing.organized = True
            existing.organized_to = result.new_path
            existing.file_path = result.new_path   # Update to new location
            self._file_index.upsert(existing)
        elif analysis:
            # Create new record if not indexed yet
            self.record_analysis(analysis)
            rec = self._file_index.get(result.original_path)
            if rec:
                rec.organized = True
                rec.organized_to = result.new_path
                self._file_index.upsert(rec)

        self._session_log.record("organized", result.original_path, {
            "new_path": result.new_path,
            "operation_id": result.operation_id,
        })

        print(
            f"[StateMapper] Indexed organization: "
            f"{os.path.basename(result.original_path)} → "
            f"{result.new_path}"
        )

    # ------------------------------------------------------------------
    # CONTEXT RETRIEVAL (used by Analyzer Stage 6 / ContextEngine)
    # ------------------------------------------------------------------

    def get_active_project(self) -> str:
        """Return the most recently active project name."""
        if self._memory_hub:
            try:
                return self._memory_hub.get_personal("projects", "current_project") or ""
            except Exception:
                pass
        return ""

    def get_recent_file_topics(self, n: int = 5) -> str:
        """Return comma-separated recent file categories/titles for context injection."""
        recent = self._file_index.list_recent(n)
        if not recent:
            return ""
        topics = [f"{r.title} ({r.category})" for r in recent if r.title]
        return ", ".join(topics[:5])

    def get_context_for_analyzer(self) -> dict:
        """
        Return a context dict for injection into FileAnalyzer analysis.
        This is what makes Nexora context-aware during file analysis.
        """
        return {
            "active_project": self.get_active_project(),
            "recent_topics": self.get_recent_file_topics(),
            "session_files": self._session_log.current_session_files()[-10:],
            "session_summary": f"Files indexed this session: "
                               f"{len(self._session_log.current_session_files())}",
        }

    # ------------------------------------------------------------------
    # SEARCH / LOOKUP
    # ------------------------------------------------------------------

    def search_files(self, query: str, max_results: int = 10) -> list[FileIndexRecord]:
        return self._file_index.search(query, max_results)

    def get_file(self, file_path: str) -> Optional[FileIndexRecord]:
        return self._file_index.get(file_path)

    def list_project_files(self, project: str) -> list[FileIndexRecord]:
        paths = self._project_map.get_files(project)
        results = []
        for path in paths:
            rec = self._file_index.get(path)
            if rec:
                results.append(rec)
        return results

    def list_projects(self) -> list[str]:
        return self._project_map.list_projects()

    def file_stats(self) -> dict:
        return self._file_index.stats()

    def summary(self) -> str:
        stats = self._file_index.stats()
        lines = [
            f"File Intelligence Index:",
            f"  Total files indexed: {stats['total_files']}",
            f"  By category: {stats['by_category']}",
        ]
        if stats["by_project"]:
            lines.append(f"  By project: {stats['by_project']}")
        session_count = len(self._session_log.current_session_files())
        lines.append(f"  Analyzed this session: {session_count}")
        return "\n".join(lines)
