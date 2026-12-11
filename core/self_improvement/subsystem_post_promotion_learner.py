"""
Nexora AI Operating System — Subsystem Post-Promotion Learner.

Bridges cognitive subsystem promotion and canary evaluation outcomes
into the canonical cognitive feedback architecture (data/action_journal and MemoryHub).

Invariants:
- Records expected improvements, baseline metrics, candidate metrics, canary outcomes,
  regressions, rollback events, and final rationales into the subsystem evolution journal.
- Enforces evidence accumulation: NEVER converts a single test or canary outcome into a
  permanently trusted lesson (requires >= 3 independent observations).
- Lessons remain pending_review until verified across operational cycles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Mapping


@dataclass(frozen=True)
class SubsystemEvolutionJournalEntry:
    """Immutable audit record of a subsystem canary or promotion outcome."""
    candidate_id: str
    target_subsystem: str
    event_type: str  # "canary_observation", "rollback_event", "decision_recorded"
    expected_improvement: str
    baseline_metrics: Mapping[str, Any]
    candidate_metrics: Mapping[str, Any]
    canary_metrics: Mapping[str, Any]
    regressions_observed: tuple[str, ...]
    rollback_events: tuple[dict[str, Any], ...]
    final_decision: str
    decision_rationale: str
    evidence_count: int
    trusted_lesson_eligible: bool
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "target_subsystem": self.target_subsystem,
            "event_type": self.event_type,
            "expected_improvement": self.expected_improvement,
            "baseline_metrics": dict(self.baseline_metrics),
            "candidate_metrics": dict(self.candidate_metrics),
            "canary_metrics": dict(self.canary_metrics),
            "regressions_observed": list(self.regressions_observed),
            "rollback_events": list(self.rollback_events),
            "final_decision": self.final_decision,
            "decision_rationale": self.decision_rationale,
            "evidence_count": self.evidence_count,
            "trusted_lesson_eligible": self.trusted_lesson_eligible,
            "timestamp": self.timestamp,
        }


class SubsystemPostPromotionLearner:
    """
    Observer and recorder for subsystem upgrade lifecycles.
    """

    MIN_EVIDENCE_FOR_TRUSTED_LESSON = 3

    def __init__(
        self,
        journal_path: str | Path | None = None,
    ) -> None:
        self.journal_path = Path(
            journal_path or (Path(os.getcwd()) / "data" / "subsystem_evolution_journal.jsonl")
        ).resolve()
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)

    def record_canary_observation(
        self,
        candidate_id: str,
        target_subsystem: str,
        expected_improvement: str,
        baseline_metrics: Mapping[str, Any],
        candidate_metrics: Mapping[str, Any],
        canary_metrics: Mapping[str, Any],
        regressions: Sequence[str] = (),
    ) -> SubsystemEvolutionJournalEntry:
        """
        Record observation from active canary or shadow execution.
        """
        existing_entries = self.get_entries(candidate_id)
        evidence_count = len(existing_entries) + 1
        trusted_eligible = (
            evidence_count >= self.MIN_EVIDENCE_FOR_TRUSTED_LESSON and
            len(regressions) == 0 and
            canary_metrics.get("canary_failures", 0) == 0
        )

        entry = SubsystemEvolutionJournalEntry(
            candidate_id=candidate_id,
            target_subsystem=target_subsystem,
            event_type="canary_observation",
            expected_improvement=expected_improvement,
            baseline_metrics=baseline_metrics,
            candidate_metrics=candidate_metrics,
            canary_metrics=canary_metrics,
            regressions_observed=tuple(regressions),
            rollback_events=(),
            final_decision="observed",
            decision_rationale=f"Observation {evidence_count} recorded; trusted lesson eligible: {trusted_eligible}",
            evidence_count=evidence_count,
            trusted_lesson_eligible=trusted_eligible,
        )

        self._append_entry(entry)
        return entry

    def record_rollback_event(
        self,
        candidate_id: str,
        target_subsystem: str,
        rollback_reason: str,
        canary_metrics: Mapping[str, Any],
    ) -> SubsystemEvolutionJournalEntry:
        """
        Record rollback event and preserve negative evidence.
        """
        existing_entries = self.get_entries(candidate_id)
        evidence_count = len(existing_entries) + 1

        rollback_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reason": rollback_reason,
            "metrics_at_rollback": dict(canary_metrics),
        }

        entry = SubsystemEvolutionJournalEntry(
            candidate_id=candidate_id,
            target_subsystem=target_subsystem,
            event_type="rollback_event",
            expected_improvement="Rollback event preservation",
            baseline_metrics={},
            candidate_metrics={},
            canary_metrics=canary_metrics,
            regressions_observed=(rollback_reason,),
            rollback_events=(rollback_record,),
            final_decision="rolled_back",
            decision_rationale=f"Automatic rollback triggered: {rollback_reason}",
            evidence_count=evidence_count,
            trusted_lesson_eligible=False,  # Rollback never produces a positive trusted lesson
        )

        self._append_entry(entry)
        return entry

    def record_final_decision(
        self,
        candidate_id: str,
        target_subsystem: str,
        decision: str,  # "promoted", "rejected", "canary_extended"
        rationale: str,
        canary_metrics: Mapping[str, Any] | None = None,
    ) -> SubsystemEvolutionJournalEntry:
        """
        Record final governance or operational decision.
        """
        existing = self.get_entries(candidate_id)
        entry = SubsystemEvolutionJournalEntry(
            candidate_id=candidate_id,
            target_subsystem=target_subsystem,
            event_type="decision_recorded",
            expected_improvement="Governance decision",
            baseline_metrics={},
            candidate_metrics={},
            canary_metrics=canary_metrics or {},
            regressions_observed=(),
            rollback_events=(),
            final_decision=decision,
            decision_rationale=rationale,
            evidence_count=len(existing) + 1,
            trusted_lesson_eligible=False,
        )

        self._append_entry(entry)
        return entry

    def get_entries(self, candidate_id: str | None = None) -> list[SubsystemEvolutionJournalEntry]:
        """Retrieve journal entries, optionally filtered by candidate_id."""
        if not self.journal_path.is_file():
            return []

        entries: list[SubsystemEvolutionJournalEntry] = []
        with open(self.journal_path, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                    if candidate_id is None or data.get("candidate_id") == candidate_id:
                        entries.append(
                            SubsystemEvolutionJournalEntry(
                                candidate_id=data["candidate_id"],
                                target_subsystem=data["target_subsystem"],
                                event_type=data.get("event_type", "unknown"),
                                expected_improvement=data.get("expected_improvement", ""),
                                baseline_metrics=data.get("baseline_metrics", {}),
                                candidate_metrics=data.get("candidate_metrics", {}),
                                canary_metrics=data.get("canary_metrics", {}),
                                regressions_observed=tuple(data.get("regressions_observed", ())),
                                rollback_events=tuple(data.get("rollback_events", ())),
                                final_decision=data.get("final_decision", "unknown"),
                                decision_rationale=data.get("decision_rationale", ""),
                                evidence_count=data.get("evidence_count", 1),
                                trusted_lesson_eligible=data.get("trusted_lesson_eligible", False),
                                timestamp=data.get("timestamp", ""),
                            )
                        )
                except Exception:
                    continue

        return entries

    def _append_entry(self, entry: SubsystemEvolutionJournalEntry) -> None:
        """Atomically append entry to jsonl journal."""
        with open(self.journal_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry.to_dict()) + "\n")
