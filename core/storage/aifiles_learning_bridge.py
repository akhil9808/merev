"""
Nexora AI Operating System — AIFiles Cognitive Learning Bridge.

Bridges AIFiles organization and storage governance outcomes into Nexora's
canonical learning architecture (ActionJournal and MemoryHub).

Invariants:
- Preserves privacy: records metadata, hashes, category rules, and constraints;
  never records raw file contents or sensitive file paths into general memory.
- Enforces evidence accumulation: never converts a single file operation outcome
  into a permanently trusted general-purpose lesson (requires >= 3 independent observations).
- Audit trail persisted to data/aifiles_learning_records.jsonl and data/action_journal/.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class AIFilesOrganizationOutcome:
    """Structured record of an AIFiles organization or storage governance operation."""
    organization_plan_id: str
    approved_operation_type: str  # "preview", "apply", "duplicate_detection", "cleanup"
    execution_result: str         # "success", "failure"
    verification_result: str      # "verified", "unverified"
    failure_classification: str | None
    recovered_or_retained_storage_bytes: int
    relevant_user_constraints: tuple[str, ...]
    evidence_count: int = 1
    trusted_lesson_eligible: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "organization_plan_id": self.organization_plan_id,
            "approved_operation_type": self.approved_operation_type,
            "execution_result": self.execution_result,
            "verification_result": self.verification_result,
            "failure_classification": self.failure_classification,
            "recovered_or_retained_storage_bytes": self.recovered_or_retained_storage_bytes,
            "relevant_user_constraints": list(self.relevant_user_constraints),
            "evidence_count": self.evidence_count,
            "trusted_lesson_eligible": self.trusted_lesson_eligible,
            "timestamp": self.timestamp,
        }


class AIFilesLearningBridge:
    """
    Connects AIFiles outcomes to Nexora's learning and memory systems.
    """

    MIN_EVIDENCE_FOR_TRUSTED_LESSON = 3

    def __init__(
        self,
        workspace_root: str | Path | None = None,
        learning_log: str | Path | None = None,
        action_journal_file: str | Path | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.learning_log = Path(
            learning_log or (self.workspace_root / "data" / "aifiles_learning_records.jsonl")
        ).resolve()
        self.action_journal_file = Path(
            action_journal_file or (self.workspace_root / "data" / "action_journal" / "action_journal.jsonl")
        ).resolve()

        self.learning_log.parent.mkdir(parents=True, exist_ok=True)
        self.action_journal_file.parent.mkdir(parents=True, exist_ok=True)

    def load_outcomes(self, operation_type: str | None = None) -> list[AIFilesOrganizationOutcome]:
        """Read past outcomes from disk."""
        if not self.learning_log.is_file():
            return []
        outcomes: list[AIFilesOrganizationOutcome] = []
        try:
            for line in self.learning_log.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                if operation_type is None or d.get("approved_operation_type") == operation_type:
                    outcomes.append(
                        AIFilesOrganizationOutcome(
                            organization_plan_id=d["organization_plan_id"],
                            approved_operation_type=d["approved_operation_type"],
                            execution_result=d["execution_result"],
                            verification_result=d["verification_result"],
                            failure_classification=d.get("failure_classification"),
                            recovered_or_retained_storage_bytes=d.get("recovered_or_retained_storage_bytes", 0),
                            relevant_user_constraints=tuple(d.get("relevant_user_constraints", ())),
                            evidence_count=d.get("evidence_count", 1),
                            trusted_lesson_eligible=d.get("trusted_lesson_eligible", False),
                            timestamp=d.get("timestamp", datetime.now(timezone.utc).isoformat()),
                        )
                    )
        except Exception:
            return []
        return outcomes

    def record_outcome(
        self,
        organization_plan_id: str,
        approved_operation_type: str,
        execution_result: str,
        verification_result: str,
        failure_classification: str | None = None,
        recovered_or_retained_storage_bytes: int = 0,
        relevant_user_constraints: Sequence[str] = (),
    ) -> AIFilesOrganizationOutcome:
        """
        Record an AIFiles organization outcome and evaluate learning readiness.
        Enforces evidence accumulation >= 3 without duplicate inflation or negative feedback bypass.
        """
        now = datetime.now(timezone.utc).isoformat()
        past = self.load_outcomes(operation_type=approved_operation_type)
        
        # Track unique successful plan IDs to prevent duplicate event replays from inflating counts
        unique_past_successful_ids = {
            p.organization_plan_id for p in past
            if p.execution_result == "success" and p.verification_result == "verified"
        }
        # Check if any past successful plans were reverted by undo
        all_past = self.load_outcomes()
        reverted_plan_ids = {
            p.organization_plan_id for p in all_past
            if p.approved_operation_type == "undo" or p.execution_result == "reverted"
        }
        effective_past_successes = unique_past_successful_ids - reverted_plan_ids

        is_new_success = (
            execution_result == "success"
            and verification_result == "verified"
            and organization_plan_id not in unique_past_successful_ids
            and organization_plan_id not in reverted_plan_ids
        )

        if is_new_success:
            evidence_count = len(effective_past_successes) + 1
        elif execution_result == "success" and verification_result == "verified" and organization_plan_id not in reverted_plan_ids:
            evidence_count = len(effective_past_successes)
        else:
            evidence_count = 0 if execution_result in ("failure", "reverted") else 1

        trusted_eligible = (
            evidence_count >= self.MIN_EVIDENCE_FOR_TRUSTED_LESSON and
            execution_result == "success" and
            verification_result == "verified" and
            failure_classification is None and
            organization_plan_id not in reverted_plan_ids
        )

        outcome = AIFilesOrganizationOutcome(
            organization_plan_id=organization_plan_id,
            approved_operation_type=approved_operation_type,
            execution_result=execution_result,
            verification_result=verification_result,
            failure_classification=failure_classification,
            recovered_or_retained_storage_bytes=recovered_or_retained_storage_bytes,
            relevant_user_constraints=tuple(relevant_user_constraints),
            evidence_count=evidence_count,
            trusted_lesson_eligible=trusted_eligible,
            timestamp=now,
        )

        # Append to learning log
        with open(self.learning_log, "a", encoding="utf-8") as f:
            f.write(json.dumps(outcome.to_dict()) + "\n")

        # Record action journal entry
        action_entry = {
            "source": "aifiles_governance",
            "action_id": organization_plan_id,
            "action_type": f"aifiles_{approved_operation_type}",
            "status": execution_result,
            "verified": (verification_result == "verified"),
            "recovered_bytes": recovered_or_retained_storage_bytes,
            "timestamp": now,
        }
        with open(self.action_journal_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(action_entry) + "\n")

        return outcome

    def record_undo(
        self,
        reverted_plan_id: str,
        reason: str = "user_undo",
        relevant_user_constraints: Sequence[str] = (),
    ) -> AIFilesOrganizationOutcome:
        """
        Record an undo operation as explicit negative learning feedback.
        Penalizes pattern eligibility and records to both learning log and action journal.
        """
        now = datetime.now(timezone.utc).isoformat()
        outcome = AIFilesOrganizationOutcome(
            organization_plan_id=reverted_plan_id,
            approved_operation_type="undo",
            execution_result="reverted",
            verification_result="verified",
            failure_classification=f"user_undo: {reason}",
            recovered_or_retained_storage_bytes=0,
            relevant_user_constraints=tuple(relevant_user_constraints),
            evidence_count=0,
            trusted_lesson_eligible=False,
            timestamp=now,
        )

        with open(self.learning_log, "a", encoding="utf-8") as f:
            f.write(json.dumps(outcome.to_dict()) + "\n")

        action_entry = {
            "source": "aifiles_governance",
            "action_id": reverted_plan_id,
            "action_type": "aifiles_undo",
            "status": "reverted",
            "verified": True,
            "recovered_bytes": 0,
            "timestamp": now,
        }
        with open(self.action_journal_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(action_entry) + "\n")

        return outcome
