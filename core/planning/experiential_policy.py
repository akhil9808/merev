"""
Nexora AI OS — Experiential Planning Policy (Phase 4 Milestone 4.2)
Governs experience-driven task formulation, lesson retrieval, constraint enforcement,
and post-execution experience evaluation.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
import re
from typing import Any, Mapping, Sequence
from uuid import uuid4


@dataclass(frozen=True)
class ExperientialPlanningRecord:
    """Canonical telemetry record for an experience-informed planning session."""

    record_id: str
    task_id: str
    goal: str
    category: str | None
    lessons_retrieved_count: int
    lessons_applied_count: int
    lessons_applied_ids: tuple[str, ...]
    applied_strategy: str | None
    user_constraints: tuple[str, ...]
    execution_succeeded: bool
    replan_count: int
    outcome_evaluation: str
    timestamp: float = field(
        default_factory=lambda: datetime.now(timezone.utc).timestamp()
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "task_id": self.task_id,
            "goal": self.goal,
            "category": self.category,
            "lessons_retrieved_count": self.lessons_retrieved_count,
            "lessons_applied_count": self.lessons_applied_count,
            "lessons_applied_ids": list(self.lessons_applied_ids),
            "applied_strategy": self.applied_strategy,
            "user_constraints": list(self.user_constraints),
            "execution_succeeded": self.execution_succeeded,
            "replan_count": self.replan_count,
            "outcome_evaluation": self.outcome_evaluation,
            "timestamp": self.timestamp,
        }


class ExperientialPlanningPolicy:
    """
    Governs experiential knowledge bridging and experience-driven planning.

    Enforces strict hierarchy:
      User constraints & governance policies > approved lessons > historical suggestions.
    """

    def __init__(
        self,
        *,
        enabled: bool = False,
        min_confidence: float = 0.70,
        max_lessons: int = 5,
        eligible_categories: Sequence[str] | None = None,
        require_approved_status: bool = True,
        reject_superseded: bool = True,
        telemetry_path: str | None = None,
    ):
        self.enabled = bool(enabled)
        self.min_confidence = float(min_confidence)
        self.max_lessons = int(max_lessons)
        self.eligible_categories = (
            set(c.strip().lower() for c in eligible_categories)
            if eligible_categories is not None
            else None
        )
        self.require_approved_status = bool(require_approved_status)
        self.reject_superseded = bool(reject_superseded)
        self.telemetry_path = (
            str(telemetry_path) if telemetry_path is not None else None
        )

    def evaluate_eligibility(
        self,
        task_goal: str,
        category: str | None = None,
        task_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> tuple[bool, str]:
        """Determine whether a task is eligible for experiential planning."""
        if not self.enabled:
            return False, "disabled_by_policy"

        if not str(task_goal or "").strip():
            return False, "empty_goal"

        if category is not None and self.eligible_categories is not None:
            norm_cat = category.strip().lower()
            if norm_cat not in self.eligible_categories:
                return False, f"category_{norm_cat}_not_whitelisted"

        return True, "policy_eligible"

    def filter_and_validate_lessons(
        self,
        candidate_lessons: Sequence[Mapping[str, Any]] | None,
        user_goal: str,
        user_constraints: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Filter, validate, and prioritize candidate experience lessons.

        Enforces:
        - Must be dict / Mapping
        - Status must be 'approved' (if require_approved_status is True)
        - Confidence >= min_confidence (default 0.70)
        - Not superseded
        - Relevance: matches goal keywords or pattern
        - Constraint compliance: user constraints strictly override lesson recommendations.
        """
        if not candidate_lessons:
            return []

        norm_goal = str(user_goal or "").strip().lower()
        if not norm_goal:
            return []

        constraints_list = [
            str(c).strip().lower() for c in (user_constraints or ()) if str(c).strip()
        ]

        # Detect negative constraints from user
        user_forbids_verify = any(
            "skip verification" in c or "no verify" in c or "do not verify" in c
            for c in constraints_list
        )
        user_forbids_summary = any(
            "no summary" in c or "raw output" in c or "skip summary" in c
            for c in constraints_list
        )
        user_forbids_write = any(
            "read only" in c or "read-only" in c or "no file write" in c or "do not write" in c
            for c in constraints_list
        )
        user_forbids_search = any(
            "no web search" in c or "no search" in c or "offline" in c
            for c in constraints_list
        )

        goal_tokens = set(re.findall(r"[a-z0-9_]+", norm_goal))

        validated: list[dict[str, Any]] = []

        for candidate in candidate_lessons:
            if not isinstance(candidate, (dict, Mapping)):
                continue

            lesson_dict = dict(candidate)
            meta = lesson_dict.get("metadata")
            if not isinstance(meta, dict):
                meta = {}

            # 1. Status verification
            status = str(
                lesson_dict.get("status")
                or meta.get("status")
                or ""
            ).strip().lower()

            if self.require_approved_status and status != "approved":
                continue

            # 2. Superseded verification
            if self.reject_superseded:
                if status == "superseded" or lesson_dict.get("superseded_by") or meta.get("superseded_by"):
                    continue

            # 3. Confidence threshold verification
            conf_val = lesson_dict.get("confidence")
            if conf_val is None:
                conf_score = lesson_dict.get("confidence_score") or meta.get("confidence_score")
                try:
                    conf = float(conf_score) / 100.0 if conf_score is not None else 0.0
                except (TypeError, ValueError):
                    conf = 0.0
            else:
                try:
                    conf = float(conf_val)
                except (TypeError, ValueError):
                    conf = 0.0

            if conf < self.min_confidence:
                continue

            # 4. Strategy & pattern extraction
            strategy = str(
                lesson_dict.get("strategy")
                or meta.get("strategy")
                or (lesson_dict.get("learning_artifact") or {}).get("strategy")
                or ""
            ).strip().lower()

            pattern = str(
                lesson_dict.get("pattern")
                or meta.get("pattern")
                or lesson_dict.get("subject")
                or ""
            ).strip().lower()

            lesson_text = str(lesson_dict.get("lesson") or "").strip().lower()
            subject_text = str(lesson_dict.get("subject") or "").strip().lower()
            task_class = str(meta.get("task_class") or "").strip().lower()

            # 5. User constraint conflict check (Strict Priority Hierarchy)
            if strategy == "verify_before_execute" and user_forbids_verify:
                # User constraint overrides lesson strategy
                continue

            if strategy == "decompose_with_summary" and user_forbids_summary:
                # User constraint overrides lesson strategy
                continue

            if user_forbids_write and ("write" in strategy or "write" in pattern or "write" in lesson_text):
                continue

            if user_forbids_search and ("search" in strategy or "search" in pattern or "search" in lesson_text):
                continue

            # 6. Relevance check
            # Pattern in goal, or tokens overlap
            is_relevant = False
            if pattern and pattern in norm_goal:
                is_relevant = True
            elif task_class and task_class in norm_goal:
                is_relevant = True
            else:
                combined_tokens = set(re.findall(r"[a-z0-9_]+", f"{lesson_text} {subject_text} {pattern}"))
                meaningful_goal_tokens = {
                    t for t in goal_tokens
                    if len(t) > 2 and t not in {"the", "and", "for", "with", "this", "that", "from"}
                }
                if meaningful_goal_tokens and (meaningful_goal_tokens & combined_tokens):
                    is_relevant = True

            if not is_relevant:
                continue

            validated.append(lesson_dict)

        # Sort by confidence descending, then preserve stable ordering
        validated.sort(
            key=lambda l: float(
                l.get("confidence")
                or (l.get("metadata") or {}).get("confidence")
                or 0.0
            ),
            reverse=True,
        )

        return validated[: self.max_lessons]

    def evaluate_lesson_outcome(
        self,
        lessons_applied: Sequence[Mapping[str, Any]] | None,
        execution_succeeded: bool,
        replan_count: int = 0,
    ) -> dict[str, Any]:
        """
        Evaluate whether applied experience lessons helped, harmed, or had neutral effect.
        """
        applied_list = list(lessons_applied or [])
        count = len(applied_list)

        if count == 0:
            return {
                "applied_count": 0,
                "outcome": "none",
                "helped": False,
                "harmed": False,
                "description": "No experience lessons applied.",
            }

        lesson_ids = [
            str(
                l.get("artifact_id")
                or (l.get("metadata") or {}).get("artifact_id")
                or l.get("id")
                or l.get("entry_id")
                or "lesson"
            )
            for l in applied_list
        ]

        if execution_succeeded and replan_count == 0:
            return {
                "applied_count": count,
                "lesson_ids": lesson_ids,
                "outcome": "helped",
                "helped": True,
                "harmed": False,
                "description": (
                    f"{count} lesson(s) applied; execution succeeded without replans."
                ),
            }
        elif not execution_succeeded:
            return {
                "applied_count": count,
                "lesson_ids": lesson_ids,
                "outcome": "harmed",
                "helped": False,
                "harmed": True,
                "description": (
                    f"{count} lesson(s) applied; task execution ultimately failed."
                ),
            }
        else:
            return {
                "applied_count": count,
                "lesson_ids": lesson_ids,
                "outcome": "neutral",
                "helped": False,
                "harmed": False,
                "description": (
                    f"{count} lesson(s) applied; execution required {replan_count} replan(s)."
                ),
            }

    def emit_telemetry(self, record_data: Mapping[str, Any]) -> None:
        """Observable structured JSONL logging of experiential planning telemetry."""
        if not self.telemetry_path:
            return

        try:
            folder = os.path.dirname(self.telemetry_path)
            if folder:
                os.makedirs(folder, exist_ok=True)

            with open(self.telemetry_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(record_data), default=str) + "\n")
        except Exception as exc:
            print(f"[ExperientialPlanningPolicy] Telemetry write failed: {exc}")
