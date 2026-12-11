"""
Nexora AI OS — FileIntelligence / ContextEngine
===============================================
Session, project, and workflow awareness for file intelligence.

This is what elevates Nexora above a simple file organizer.
ContextEngine answers questions like:
  - "What project is the user currently working on?"
  - "What have they been doing in the last hour?"
  - "Are these two files related?"
  - "Should this new PDF go to the same project as yesterday's PDF?"
  - "This is the 4th time today a file came from this source — pattern?"

ContextEngine pulls context from:
  1. StateMapper's FileIndexStore (file history)
  2. MemoryHub personal store (user's declared projects/goals)
  3. StateManager task history (what the user asked Nexora to do)
  4. Behavioral patterns (time-of-day, recurring workflows)

Output is a context dict injected into FileAnalyzer.analyze() calls
so every analysis is enriched with "what the user is actually doing."

Integration:
  - Called by FileIntelligenceBridge.analyze() before each analysis
  - Also used by AgentLoop._is_file_request() enrichment
  - Enriched context feeds Analyzer Stage 4 (organization planning)
    and Stage 6 (context injection)
"""

import os
import time
from collections import Counter
from typing import Optional

from core.file_intelligence.state_mapper import StateMapper, FileIndexRecord


# ---------------------------------------------------------------------------
# PATTERN DETECTION
# ---------------------------------------------------------------------------

class _PatternDetector:
    """
    Lightweight heuristic pattern detection over recent file events.
    Detects: burst uploads, recurring workflows, project switches.
    """

    def detect_burst(self, recent_records: list[FileIndexRecord], window_minutes: int = 10) -> dict:
        """
        Detect if many files of the same type appeared in a short window.
        Returns burst info dict or empty dict.
        """
        if len(recent_records) < 3:
            return {}

        cutoff = time.time() - window_minutes * 60
        in_window = []
        for rec in recent_records:
            try:
                ts = time.mktime(time.strptime(rec.last_seen, "%Y-%m-%dT%H:%M:%S"))
                if ts >= cutoff:
                    in_window.append(rec)
            except Exception:
                continue

        if len(in_window) < 3:
            return {}

        cats = Counter(r.category for r in in_window)
        most_common_cat, count = cats.most_common(1)[0]

        if count >= 3:
            return {
                "burst_detected": True,
                "category": most_common_cat,
                "count": count,
                "window_minutes": window_minutes,
            }
        return {}

    def detect_project_continuation(
        self,
        current_category: str,
        current_tags: list,
        recent_records: list[FileIndexRecord],
        lookback: int = 20,
    ) -> str:
        """
        If recent files share tags/category with the current file,
        infer the user is continuing work on the same project.
        Returns project name or empty string.
        """
        recent = recent_records[:lookback]
        if not recent:
            return ""

        current_tokens = set(current_tags + [current_category])
        project_scores: dict[str, int] = {}

        for rec in recent:
            if not rec.project:
                continue
            rec_tokens = set(rec.tags + [rec.category])
            overlap = len(current_tokens & rec_tokens)
            if overlap > 0:
                project_scores[rec.project] = project_scores.get(rec.project, 0) + overlap

        if not project_scores:
            return ""

        best = max(project_scores, key=project_scores.get)
        if project_scores[best] >= 2:
            return best
        return ""

    def detect_time_of_day_pattern(self) -> str:
        """Return a label for the current time-of-day workflow window."""
        hour = time.localtime().tm_hour
        if 6 <= hour < 9:
            return "morning_startup"
        elif 9 <= hour < 12:
            return "morning_work"
        elif 12 <= hour < 14:
            return "midday"
        elif 14 <= hour < 18:
            return "afternoon_work"
        elif 18 <= hour < 22:
            return "evening_work"
        else:
            return "off_hours"


# ---------------------------------------------------------------------------
# MAIN CONTEXT ENGINE
# ---------------------------------------------------------------------------

class ContextEngine:
    """
    Builds enriched context dicts for file analysis and organization.

    Usage:
        engine = ContextEngine(state_mapper, memory_hub)
        context = engine.build_context(
            file_path="/path/to/new_file.pdf",
            category="research",
            tags=["machine learning", "papers"]
        )
        result = analyzer.analyze(file_path, context=context)
    """

    def __init__(
        self,
        state_mapper: Optional[StateMapper] = None,
        memory_hub=None,
    ):
        self._state_mapper = state_mapper or StateMapper()
        self._memory_hub = memory_hub
        self._pattern_detector = _PatternDetector()

    # ------------------------------------------------------------------
    # PRIMARY CONTEXT BUILDER
    # ------------------------------------------------------------------

    def build_context(
        self,
        file_path: str = "",
        category: str = "",
        tags: Optional[list] = None,
        force_project: str = "",
    ) -> dict:
        """
        Build a full context dict for injection into FileAnalyzer.

        Returns:
        {
            "active_project": str,
            "recent_topics": str,
            "session_summary": str,
            "related_files": list,
            "workflow_pattern": str,
            "time_context": str,
            "burst_info": dict,
            "continuation_project": str,
        }
        """
        tags = tags or []
        context: dict = {}

        # 1. Active project from MemoryHub or StateMapper
        if force_project:
            context["active_project"] = force_project
        else:
            context["active_project"] = self._get_active_project()

        # 2. Recent file topics (last 10 files)
        context["recent_topics"] = self._state_mapper.get_recent_file_topics(10)

        # 3. Session summary
        base_ctx = self._state_mapper.get_context_for_analyzer()
        context["session_summary"] = base_ctx.get("session_summary", "")
        context["session_files"] = base_ctx.get("session_files", [])

        # 4. Related files (files with similar tags/category)
        if file_path or category:
            context["related_files"] = self._find_related_files(
                file_path, category, tags
            )
        else:
            context["related_files"] = []

        # 5. Burst detection
        recent_records = self._state_mapper._file_index.list_recent(30)
        burst = self._pattern_detector.detect_burst(recent_records)
        context["burst_info"] = burst
        if burst.get("burst_detected"):
            print(
                f"[ContextEngine] Burst detected: "
                f"{burst['count']} {burst['category']} files in "
                f"{burst['window_minutes']}min"
            )

        # 6. Project continuation inference
        if not context["active_project"] and (category or tags):
            inferred = self._pattern_detector.detect_project_continuation(
                category, tags, recent_records
            )
            if inferred:
                context["continuation_project"] = inferred
                print(f"[ContextEngine] Inferred project continuation: {inferred}")
            else:
                context["continuation_project"] = ""
        else:
            context["continuation_project"] = context["active_project"]

        # 7. Time of day workflow
        context["time_context"] = self._pattern_detector.detect_time_of_day_pattern()

        # 8. Workflow pattern label (for LLM prompt enrichment)
        context["workflow_pattern"] = self._infer_workflow_pattern(context)

        return context

    # ------------------------------------------------------------------
    # RELATED FILES FINDER
    # ------------------------------------------------------------------

    def _find_related_files(
        self,
        file_path: str,
        category: str,
        tags: list,
        max_results: int = 5,
    ) -> list[dict]:
        """
        Find semantically related files from the index.
        Uses token overlap on tags + category (no LLM call needed).
        """
        query_tokens = set(tags + [category])
        if not query_tokens:
            return []

        candidates = self._state_mapper._file_index.list_recent(100)
        norm_path = os.path.normpath(file_path) if file_path else ""

        scored = []
        for rec in candidates:
            # Skip the file itself
            if norm_path and os.path.normpath(rec.file_path) == norm_path:
                continue
            rec_tokens = set(rec.tags + [rec.category])
            overlap = len(query_tokens & rec_tokens)
            if overlap > 0:
                scored.append((overlap, rec))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "file_path": r.file_path,
                "title": r.title,
                "category": r.category,
                "project": r.project,
                "overlap_score": score,
            }
            for score, r in scored[:max_results]
        ]

    # ------------------------------------------------------------------
    # ACTIVE PROJECT RESOLUTION
    # ------------------------------------------------------------------

    def _get_active_project(self) -> str:
        """
        Resolve active project from multiple sources:
        1. MemoryHub personal store (explicit declaration: "my project is X")
        2. Most recent project from file index
        3. Empty string if unknown
        """
        # Source 1: explicit declaration in MemoryHub
        if self._memory_hub:
            try:
                proj = self._memory_hub.get_personal("projects", "current_project")
                if proj:
                    return str(proj)
            except Exception:
                pass

        # Source 2: most recently seen project in file index
        recent = self._state_mapper._file_index.list_recent(20)
        projects = [r.project for r in recent if r.project]
        if projects:
            # Most frequent project in recent files
            freq = Counter(projects)
            return freq.most_common(1)[0][0]

        return ""

    # ------------------------------------------------------------------
    # WORKFLOW PATTERN INFERENCE
    # ------------------------------------------------------------------

    def _infer_workflow_pattern(self, context: dict) -> str:
        """
        Return a human-readable workflow pattern label.
        Used to enrich LLM prompts with "what the user is doing."
        """
        burst = context.get("burst_info", {})
        time_ctx = context.get("time_context", "")
        project = context.get("active_project", "")
        session_count = len(context.get("session_files", []))

        if burst.get("burst_detected"):
            return f"bulk_{burst.get('category', 'file')}_import"

        if session_count > 20:
            return "heavy_file_processing_session"

        if project and session_count > 5:
            return f"active_project_work_{project}"

        if time_ctx in ("morning_startup",):
            return "morning_file_review"

        if time_ctx in ("evening_work", "off_hours"):
            return "after_hours_processing"

        return "routine_file_management"

    # ------------------------------------------------------------------
    # SESSION SUMMARY (for AgentLoop context injection)
    # ------------------------------------------------------------------

    def get_session_summary_for_agent(self) -> str:
        """
        Returns a compact summary of file activity for injection
        into AgentLoop prompts (so the agent knows what's been processed).
        """
        stats = self._state_mapper.file_stats()
        recent = self._state_mapper._file_index.list_recent(5)
        project = self._get_active_project()

        lines = []
        if project:
            lines.append(f"Active project: {project}")
        if stats["total_files"]:
            lines.append(f"Files in index: {stats['total_files']}")
        if recent:
            titles = [r.title or r.file_name for r in recent[:3]]
            lines.append(f"Recently analyzed: {', '.join(titles)}")

        return ". ".join(lines) if lines else ""

    # ------------------------------------------------------------------
    # PROJECT CONTINUITY
    # ------------------------------------------------------------------

    def detect_project_switch(
        self, new_category: str, new_tags: list
    ) -> Optional[str]:
        """
        Detect if the user appears to be switching projects based on
        a new file's characteristics vs. recent file history.
        Returns the new project name if a switch is detected, else None.
        """
        active = self._get_active_project()
        if not active:
            return None

        active_files = self._state_mapper.list_project_files(active)
        if not active_files:
            return None

        # Check if new file's tags match active project's vocabulary
        active_tokens: set = set()
        for f in active_files[:20]:
            active_tokens.update(f.tags)
            active_tokens.add(f.category)

        new_tokens = set(new_tags + [new_category])
        overlap = len(new_tokens & active_tokens)
        total = len(new_tokens | active_tokens)
        similarity = overlap / total if total else 0

        if similarity < 0.1 and len(new_tokens) > 1:
            # Very low overlap — likely a different project
            print(f"[ContextEngine] Possible project switch detected "
                  f"(similarity={similarity:.2f} with '{active}')")
            return active  # Return current project name as the "switched from"
        return None

    # ------------------------------------------------------------------
    # STATS
    # ------------------------------------------------------------------

    def summary(self) -> str:
        """Human-readable summary of current context engine state."""
        project = self._get_active_project()
        stats = self._state_mapper.file_stats()
        lines = [
            "=== Context Engine State ===",
            f"Active project : {project or 'None'}",
            f"Files indexed  : {stats['total_files']}",
            f"Time context   : {self._pattern_detector.detect_time_of_day_pattern()}",
        ]
        if stats.get("by_project"):
            lines.append(f"Known projects : {list(stats['by_project'].keys())}")
        return "\n".join(lines)
