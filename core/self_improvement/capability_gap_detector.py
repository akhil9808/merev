"""Nexora AI OS — Autonomous Capability Gap Detector.

Analyzes execution records and episodic memory traces to detect recurrent
missing tools, unhandled capabilities, and execution failures.
Transforms detected gaps into evidence-backed candidates for the governed
learning pipeline (IMP-022 -> IMP-023 -> IMP-024).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional


@dataclass(frozen=True)
class CapabilityGap:
    """Represents a recurrent capability deficiency identified from execution traces."""

    gap_id: str
    gap_type: str  # "missing_tool", "tool_error", "unhandled_intent"
    target_capability: str
    suggested_tool_name: str
    description: str
    occurrence_count: int
    sample_queries: tuple[str, ...]
    sample_error_traces: tuple[str, ...]
    supporting_record_ids: tuple[str, ...]
    confidence: float

    def to_candidate_lesson(self) -> dict[str, Any]:
        """Convert gap into a candidate lesson compatible with MemoryHub.stage_learning()."""
        candidate_id = f"gap-{self.gap_id}"
        return {
            "candidate_id": candidate_id,
            "type": "experience_lesson",
            "subject": f"capability_gap:{self.target_capability}",
            "lesson": (
                f"Autonomous capability gap detected: {self.description}. "
                f"Requires development of tool '{self.suggested_tool_name}' "
                f"for capability '{self.target_capability}'."
            ),
            "status": "pending_review",
            "supporting_experience_ids": list(self.supporting_record_ids),
            "sample_size": self.occurrence_count,
            "success_count": 0,
            "failure_count": self.occurrence_count,
            "success_rate": 0.0,
            "confidence_score": self.confidence,
            "metadata": {
                "gap_type": self.gap_type,
                "target_capability": self.target_capability,
                "suggested_tool_name": self.suggested_tool_name,
                "sample_queries": list(self.sample_queries),
            },
        }


class CapabilityGapDetector:
    """Scans episodic memory and execution records to discover capability gaps."""

    # Heuristic patterns identifying missing tool or unhandled capability errors
    _MISSING_TOOL_PATTERNS = (
        re.compile(r"tool\s+['\"]?([a-z0-9_-]+)['\"]?\s+(?:not found|could not be loaded|does not exist)", re.IGNORECASE),
        re.compile(r"unknown\s+tool\s+['\"]?([a-z0-9_-]+)['\"]?", re.IGNORECASE),
        re.compile(r"no\s+(?:matching\s+)?tool\s+(?:found\s+)?for\s+(?:capability\s+)?['\"]?([a-z0-9_-]+)['\"]?", re.IGNORECASE),
        re.compile(r"missing\s+dependency\s+capability:\s*([a-z0-9_-]+)", re.IGNORECASE),
    )

    def __init__(self, min_recurrence: int = 2) -> None:
        """Initialize detector with minimum recurrence threshold to reject one-off noise."""
        if min_recurrence < 1:
            raise ValueError("min_recurrence must be at least 1")
        self._min_recurrence = min_recurrence

    def detect_gaps(
        self,
        execution_records: Iterable[dict[str, Any]],
    ) -> list[CapabilityGap]:
        """Analyze execution records and return grouped, validated capability gaps."""
        clusters: dict[str, dict[str, Any]] = {}

        for rec in execution_records or ():
            if not isinstance(rec, dict):
                continue

            status = str(rec.get("status") or "").lower()
            if status in ("failure", "failed", "error"):
                success = False
            else:
                success = bool(rec.get("success", True))
            error = str(rec.get("error") or rec.get("error_message") or rec.get("data") or "").strip()
            task_or_query = str(rec.get("task") or rec.get("query") or rec.get("description") or "").strip()
            tool_name = str(rec.get("tool_name") or rec.get("tool") or "").strip()
            capability = str(rec.get("capability") or rec.get("capability_type") or "").strip()
            record_id = str(rec.get("execution_id") or rec.get("id") or rec.get("step_id") or "").strip()

            # Identify if this record represents a failure
            is_error = (not success) or bool(error) or error.startswith("[ERROR]")
            if not is_error:
                continue

            # Check for missing tool or capability patterns
            gap_type, detected_capability, detected_tool = self._classify_failure(
                error=error,
                task=task_or_query,
                tool_name=tool_name,
                capability=capability,
            )

            if not detected_capability and not detected_tool:
                continue

            canonical_key = f"{gap_type}:{detected_capability}:{detected_tool}".lower()

            if canonical_key not in clusters:
                clusters[canonical_key] = {
                    "gap_type": gap_type,
                    "target_capability": detected_capability or "tool_execute",
                    "suggested_tool_name": detected_tool or self._slugify(detected_capability),
                    "queries": [],
                    "errors": [],
                    "record_ids": [],
                    "count": 0,
                }

            entry = clusters[canonical_key]
            entry["count"] += 1
            if task_or_query and task_or_query not in entry["queries"]:
                entry["queries"].append(task_or_query)
            if error and error not in entry["errors"]:
                entry["errors"].append(error)
            if record_id and record_id not in entry["record_ids"]:
                entry["record_ids"].append(record_id)

        # Filter by minimum recurrence threshold
        gaps: list[CapabilityGap] = []
        for key, data in sorted(clusters.items()):
            count = data["count"]
            if count < self._min_recurrence:
                continue

            # Deterministic ID based on canonical key
            gap_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
            target_cap = data["target_capability"]
            tool_name = data["suggested_tool_name"]

            desc = f"Recurrent failure in capability '{target_cap}' across {count} executions"
            if data["gap_type"] == "missing_tool":
                desc = f"Missing tool '{tool_name}' required for '{target_cap}' ({count} recorded failures)"

            confidence = min(0.95, 0.5 + (count * 0.15))

            gaps.append(
                CapabilityGap(
                    gap_id=gap_id,
                    gap_type=data["gap_type"],
                    target_capability=target_cap,
                    suggested_tool_name=tool_name,
                    description=desc,
                    occurrence_count=count,
                    sample_queries=tuple(data["queries"][:5]),
                    sample_error_traces=tuple(data["errors"][:5]),
                    supporting_record_ids=tuple(data["record_ids"][:10]),
                    confidence=round(confidence, 2),
                )
            )

        return gaps

    def detect_and_stage(
        self,
        memory_hub: Any,
        execution_records: Iterable[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Discover gaps and directly stage them into MemoryHub.stage_learning()."""
        gaps = self.detect_gaps(execution_records)
        staged: list[dict[str, Any]] = []

        stage_fn = getattr(memory_hub, "stage_learning", None)
        if not callable(stage_fn):
            raise TypeError("memory_hub must expose callable stage_learning()")

        for gap in gaps:
            lesson = gap.to_candidate_lesson()
            candidate_id = lesson.get("candidate_id", gap.gap_id)
            try:
                try:
                    res = stage_fn(lesson)
                except TypeError:
                    res = stage_fn(candidate_id, lesson)
                staged.append(res if isinstance(res, dict) else lesson)
            except Exception:
                # Deduplication or schema rejection handling
                continue

        return staged

    def _classify_failure(
        self,
        error: str,
        task: str,
        tool_name: str,
        capability: str,
    ) -> tuple[str, str, str]:
        """Classify failure trace into gap_type, target_capability, suggested_tool."""
        combined_text = f"{error} {task}".strip()

        # 1. Match missing tool patterns in error text
        for pat in self._MISSING_TOOL_PATTERNS:
            m = pat.search(error)
            if m:
                extracted = m.group(1).lower().replace(" ", "_")
                cap = capability or "tool_execute"
                return "missing_tool", cap, extracted

        # 2. Check for explicit missing tool keywords in task
        explicit_need = re.search(
            r"\b(?:create|need|missing|require|add)\s+(?:a\s+)?(?:tool|capability)\s+(?:for\s+|named\s+)?([a-z0-9_-]+)",
            combined_text,
            re.IGNORECASE,
        )
        if explicit_need:
            extracted = explicit_need.group(1).lower().replace(" ", "_")
            return "missing_tool", capability or "tool_execute", extracted

        # 3. Known capability failed without a concrete tool
        if capability and not tool_name:
            return "missing_tool", capability, self._slugify(capability)

        # 4. Known tool execution returned an error
        if tool_name and (not success if 'success' in locals() else True):
            return "tool_error", capability or "tool_execute", tool_name

        return "unknown", capability, tool_name

    @staticmethod
    def _slugify(text: str) -> str:
        """Create a safe, deterministic tool name from capability text."""
        cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
        return (cleaned or "unnamed_capability")[:40]
