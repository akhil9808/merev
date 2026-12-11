"""
Nexora AI Operating System — Subsystem Atomic Promoter.

Manages atomic, recoverable code promotion and rollback for core cognitive subsystems.

Invariants:
- Preserves the existing known-good production version with full cryptographic verification.
- Re-verifies candidate file SHA-256 immediately before any swap (pre-flight check).
- Uses atomic file replacement (tempfile + os.replace) to prevent partial writes.
- Verifies target file SHA-256 immediately after swap (post-flight check); auto-rolls back if mismatch.
- Rollback restores the exact previous known-good version and verifies base SHA-256.
- Preserves lifecycle state and provenance records across system restarts.
- Fails closed whenever state is ambiguous or interrupted.
- During Milestone 4, actual production replacement is NEVER executed without explicit user confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Mapping

from core.self_improvement.candidate_workspace_manager import (
    CandidateArtifact,
    CandidateStatus,
    CandidateWorkspaceManager,
)


class SubsystemPromotionState(str, Enum):
    STAGED = "staged"
    PROMOTING = "promoting"
    ACTIVE_CANARY = "active_canary"
    PROMOTED = "promoted"
    ROLLING_BACK = "rolling_back"
    ROLLED_BACK = "rolled_back"
    FAILED_CLOSED = "failed_closed"


@dataclass(frozen=True)
class SubsystemPromotionRecord:
    """Cryptographically bound record of a subsystem promotion and rollback lifecycle."""
    candidate_id: str
    target_subsystem: str
    candidate_sha256: str
    base_version_sha256: str
    backup_path: str
    backup_sha256: str
    status: SubsystemPromotionState
    promoted_at: str | None = None
    rolled_back_at: str | None = None
    rollback_reason: str | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)
    lifecycle_history: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "target_subsystem": self.target_subsystem,
            "candidate_sha256": self.candidate_sha256,
            "base_version_sha256": self.base_version_sha256,
            "backup_path": self.backup_path,
            "backup_sha256": self.backup_sha256,
            "status": self.status.value,
            "promoted_at": self.promoted_at,
            "rolled_back_at": self.rolled_back_at,
            "rollback_reason": self.rollback_reason,
            "provenance": dict(self.provenance),
            "lifecycle_history": list(self.lifecycle_history),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SubsystemPromotionRecord:
        return cls(
            candidate_id=data["candidate_id"],
            target_subsystem=data["target_subsystem"],
            candidate_sha256=data["candidate_sha256"],
            base_version_sha256=data["base_version_sha256"],
            backup_path=data["backup_path"],
            backup_sha256=data["backup_sha256"],
            status=SubsystemPromotionState(data["status"]),
            promoted_at=data.get("promoted_at"),
            rolled_back_at=data.get("rolled_back_at"),
            rollback_reason=data.get("rollback_reason"),
            provenance=dict(data.get("provenance", {})),
            lifecycle_history=tuple(data.get("lifecycle_history", ())),
        )


class SubsystemAtomicPromoter:
    """
    Executes atomic promotion and rollback for cognitive subsystems with
    cryptographic verification and fail-closed state recovery.
    """

    def __init__(
        self,
        workspace_root: str | Path | None = None,
        backup_root: str | Path | None = None,
        state_file: str | Path | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.backup_root = Path(
            backup_root or (self.workspace_root / ".backups" / "cognitive_subsystems")
        ).resolve()
        self.state_file = Path(
            state_file or (self.workspace_root / "data" / "subsystem_promotions.json")
        ).resolve()

        self.backup_root.mkdir(parents=True, exist_ok=True)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)

    def compute_sha256(self, path: Path | str) -> str:
        """Compute SHA-256 of file on disk."""
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"File not found: {p}")
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def prepare_promotion(
        self,
        candidate_artifact: CandidateArtifact,
        target_path: Path | str | None = None,
    ) -> SubsystemPromotionRecord:
        """
        Validate prerequisites and create known-good backup before promotion.
        """
        now = datetime.now(timezone.utc).isoformat()
        target = Path(target_path or (self.workspace_root / candidate_artifact.target_subsystem)).resolve()
        cand_file = Path(candidate_artifact.candidate_file_path).resolve()

        if not target.is_file():
            raise FileNotFoundError(f"Target subsystem file does not exist: {target}")

        if not cand_file.is_file():
            raise FileNotFoundError(f"Candidate file does not exist: {cand_file}")

        # Pre-flight Check 1: Candidate file hash must match artifact record
        current_cand_hash = self.compute_sha256(cand_file)
        if current_cand_hash != candidate_artifact.candidate_sha256:
            raise ValueError(
                f"Candidate hash mismatch: expected {candidate_artifact.candidate_sha256}, "
                f"found {current_cand_hash}. Aborting promotion preparation."
            )

        # Pre-flight Check 2: Target current file hash must match recorded base hash
        current_base_hash = self.compute_sha256(target)
        if current_base_hash != candidate_artifact.base_version_sha256:
            raise ValueError(
                f"Production base hash drift detected: expected {candidate_artifact.base_version_sha256}, "
                f"found {current_base_hash}. Aborting promotion preparation."
            )

        # Create known-good backup
        subsys_backup_dir = self.backup_root / candidate_artifact.candidate_id
        subsys_backup_dir.mkdir(parents=True, exist_ok=True)
        backup_file = subsys_backup_dir / f"base_{current_base_hash[:16]}.py"

        shutil.copy2(target, backup_file)
        backup_hash = self.compute_sha256(backup_file)
        if backup_hash != current_base_hash:
            raise IOError("Backup file corrupted during creation")

        record = SubsystemPromotionRecord(
            candidate_id=candidate_artifact.candidate_id,
            target_subsystem=candidate_artifact.target_subsystem,
            candidate_sha256=current_cand_hash,
            base_version_sha256=current_base_hash,
            backup_path=str(backup_file),
            backup_sha256=backup_hash,
            status=SubsystemPromotionState.STAGED,
            provenance={
                "prepared_at": now,
                "target_resolved": str(target),
            },
            lifecycle_history=(
                {
                    "event": "prepared",
                    "timestamp": now,
                    "base_hash": current_base_hash,
                    "backup_path": str(backup_file),
                },
            ),
        )

        self._save_record(record)
        return record

    def promote_atomic(
        self,
        candidate_artifact: CandidateArtifact,
        target_path: Path | str | None = None,
        allow_live_mutation: bool = False,
    ) -> SubsystemPromotionRecord:
        """
        Execute atomic swap with pre-flight and post-flight verification.
        Requires allow_live_mutation=True (strictly guarded for staging/canary).
        """
        target = Path(target_path or (self.workspace_root / candidate_artifact.target_subsystem)).resolve()
        cand_file = Path(candidate_artifact.candidate_file_path).resolve()

        # Guard: In Milestone 4, actual live production mutation requires explicit allow_live_mutation
        if not allow_live_mutation:
            raise PermissionError(
                "Live production mutation is NOT authorized in Milestone 4 without explicit "
                "activation confirmation. Use a staging target or set allow_live_mutation=True for test environments."
            )

        # Governance Gate: Candidate MUST be explicitly human-approved with bound approval_record
        if candidate_artifact.status != CandidateStatus.APPROVED:
            raise PermissionError(
                f"Promotion denied: candidate '{candidate_artifact.candidate_id}' has status "
                f"'{candidate_artifact.status.value}', expected 'approved'."
            )
        approval_rec = getattr(candidate_artifact, "approval_record", None)
        if not isinstance(approval_rec, Mapping) or not approval_rec.get("approved_by"):
            raise PermissionError(
                f"Promotion denied: candidate '{candidate_artifact.candidate_id}' lacks a bound human approval_record."
            )
        if (
            approval_rec.get("candidate_sha256") != candidate_artifact.candidate_sha256
            or approval_rec.get("target_subsystem") != candidate_artifact.target_subsystem
        ):
            raise PermissionError(
                "Promotion denied: approval_record binding mismatch (candidate_sha256 or target_subsystem)."
            )

        # Step 1: Prepare and backup base version
        record = self.prepare_promotion(candidate_artifact, target_path=target)

        now = datetime.now(timezone.utc).isoformat()
        cand_code = cand_file.read_bytes()

        # Pre-flight Check: Re-verify candidate hash immediately before swap
        current_cand_hash = hashlib.sha256(cand_code).hexdigest()
        if current_cand_hash != candidate_artifact.candidate_sha256:
            raise ValueError("Candidate altered immediately prior to atomic swap! Aborting.")

        # Step 2: Atomic write via NamedTemporaryFile in same directory
        temp_dir = target.parent
        temp_file = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                suffix=".tmp_prom",
                delete=False,
                dir=temp_dir,
            ) as tmp:
                tmp.write(cand_code)
                tmp.flush()
                os.fsync(tmp.fileno())
                temp_file = Path(tmp.name)

            # Atomic rename (POSIX atomic, Win32 atomic via os.replace)
            os.replace(temp_file, target)
            temp_file = None

            # Post-flight Check: Verify new file on disk matches candidate hash exactly
            new_target_hash = self.compute_sha256(target)
            if new_target_hash != candidate_artifact.candidate_sha256:
                # Post-flight verification failed! Instant auto-rollback
                self._execute_file_restore(Path(record.backup_path), target, record.backup_sha256)
                raise ValueError(
                    f"Post-flight hash check failed: expected {candidate_artifact.candidate_sha256}, "
                    f"found {new_target_hash}. Automatically rolled back."
                )

            # Promotion succeeded
            updated_record = SubsystemPromotionRecord(
                candidate_id=record.candidate_id,
                target_subsystem=record.target_subsystem,
                candidate_sha256=record.candidate_sha256,
                base_version_sha256=record.base_version_sha256,
                backup_path=record.backup_path,
                backup_sha256=record.backup_sha256,
                status=SubsystemPromotionState.PROMOTED,
                promoted_at=now,
                rolled_back_at=None,
                rollback_reason=None,
                provenance=record.provenance,
                lifecycle_history=record.lifecycle_history + (
                    {
                        "event": "promoted_atomic",
                        "timestamp": now,
                        "promoted_hash": new_target_hash,
                    },
                ),
            )
            self._save_record(updated_record)
            return updated_record

        except Exception as e:
            # Clean up temp file if still present
            if temp_file and temp_file.is_file():
                try:
                    temp_file.unlink()
                except OSError:
                    pass

            # Ensure target is restored if it was disturbed
            if target.is_file():
                try:
                    t_hash = self.compute_sha256(target)
                    if t_hash != candidate_artifact.candidate_sha256 and t_hash != record.base_version_sha256:
                        self._execute_file_restore(Path(record.backup_path), target, record.backup_sha256)
                except Exception:
                    pass

            raise e

    def rollback_atomic(
        self,
        record: SubsystemPromotionRecord,
        target_path: Path | str | None = None,
        reason: str = "Rollback triggered",
    ) -> SubsystemPromotionRecord:
        """
        Atomically restore previous known-good version from backup and verify hash.
        """
        target = Path(target_path or (self.workspace_root / record.target_subsystem)).resolve()
        backup_file = Path(record.backup_path).resolve()
        now = datetime.now(timezone.utc).isoformat()

        if not backup_file.is_file():
            raise FileNotFoundError(f"Known-good backup missing: {backup_file}")

        # Verify backup integrity before restore
        backup_hash = self.compute_sha256(backup_file)
        if backup_hash != record.base_version_sha256 or backup_hash != record.backup_sha256:
            raise ValueError(
                f"Backup file corrupted: expected {record.base_version_sha256}, found {backup_hash}. "
                "Failing closed."
            )

        # Execute atomic restore
        self._execute_file_restore(backup_file, target, record.base_version_sha256)

        # Post-restore verification
        current_target_hash = self.compute_sha256(target)
        if current_target_hash != record.base_version_sha256:
            raise ValueError(
                f"Target hash after rollback mismatch: expected {record.base_version_sha256}, "
                f"found {current_target_hash}"
            )

        rolled_back_record = SubsystemPromotionRecord(
            candidate_id=record.candidate_id,
            target_subsystem=record.target_subsystem,
            candidate_sha256=record.candidate_sha256,
            base_version_sha256=record.base_version_sha256,
            backup_path=record.backup_path,
            backup_sha256=record.backup_sha256,
            status=SubsystemPromotionState.ROLLED_BACK,
            promoted_at=record.promoted_at,
            rolled_back_at=now,
            rollback_reason=reason,
            provenance=record.provenance,
            lifecycle_history=record.lifecycle_history + (
                {
                    "event": "rolled_back_atomic",
                    "timestamp": now,
                    "reason": reason,
                    "restored_hash": current_target_hash,
                },
            ),
        )
        self._save_record(rolled_back_record)
        return rolled_back_record

    def _execute_file_restore(self, backup_file: Path, target_file: Path, expected_hash: str) -> None:
        """Helper to atomically replace target with backup."""
        temp_dir = target_file.parent
        backup_bytes = backup_file.read_bytes()
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".tmp_restore",
            delete=False,
            dir=temp_dir,
        ) as tmp:
            tmp.write(backup_bytes)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp_path = Path(tmp.name)

        os.replace(tmp_path, target_file)
        post_hash = self.compute_sha256(target_file)
        if post_hash != expected_hash:
            raise ValueError(f"Restored file hash mismatch: expected {expected_hash}, found {post_hash}")

    def load_state(self, candidate_id: str) -> SubsystemPromotionRecord | None:
        """Load promotion record from persistent state file."""
        if not self.state_file.is_file():
            return None
        try:
            records = json.loads(self.state_file.read_text(encoding="utf-8"))
            if candidate_id in records:
                return SubsystemPromotionRecord.from_dict(records[candidate_id])
        except Exception:
            return None
        return None

    def _save_record(self, record: SubsystemPromotionRecord) -> None:
        """Persist promotion record to state file atomically."""
        records: dict[str, Any] = {}
        if self.state_file.is_file():
            try:
                records = json.loads(self.state_file.read_text(encoding="utf-8"))
            except Exception:
                records = {}

        records[record.candidate_id] = record.to_dict()

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".tmp_json",
            delete=False,
            dir=self.state_file.parent,
            encoding="utf-8",
        ) as tmp:
            json.dump(records, tmp, indent=2)
            tmp_path = Path(tmp.name)

        os.replace(tmp_path, self.state_file)
