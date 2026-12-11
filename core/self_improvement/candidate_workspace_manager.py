"""
Nexora AI Operating System — Candidate Workspace & Artifact Manager.

Manages isolated candidate workspaces and cryptographic artifact records
for proposed cognitive subsystem upgrades.

Invariants:
- Candidate source is stored strictly separated from active production source (.candidates/).
- Target files must belong to an explicit subsystem allowlist.
- Path traversal and symlink/junction escapes are strictly prevented.
- No direct writes into active production source files during development or staging.
- Artifact immutability: Any change to candidate code after verification begins
  immediately invalidates prior verification and approval evidence.
- Existing candidate records and recovery artifacts are never overwritten.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping
import uuid


class CandidateStatus(str, Enum):
    STAGED = "staged"
    ANALYZED = "analyzed"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    INVALIDATED = "invalidated"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True)
class CandidateArtifact:
    """Cryptographically bound metadata for a subsystem upgrade candidate."""
    candidate_id: str
    target_subsystem: str
    candidate_sha256: str
    base_version_sha256: str
    status: CandidateStatus
    workspace_dir: str
    candidate_file_path: str
    created_at: str
    updated_at: str
    provenance: Mapping[str, Any] = field(default_factory=dict)
    verification_history: tuple[dict[str, Any], ...] = ()
    approval_record: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "target_subsystem": self.target_subsystem,
            "candidate_sha256": self.candidate_sha256,
            "base_version_sha256": self.base_version_sha256,
            "status": self.status.value,
            "workspace_dir": self.workspace_dir,
            "candidate_file_path": self.candidate_file_path,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": dict(self.provenance),
            "verification_history": list(self.verification_history),
            "approval_record": dict(self.approval_record),
        }


class CandidateWorkspaceManager:
    """
    Governed manager for isolated candidate workspaces and artifact lifecycle.
    """

    # Subsystem targets eligible for Phase 3 candidate development
    APPROVED_SUBSYSTEM_ALLOWLIST = frozenset({
        "core/planning/planning_engine.py",
        "core/planning/goal_decomposer.py",
        "core/planning/priority_engine.py",
        "core/planning/task_graph.py",
        "core/evaluation/objective_evaluator.py",
        "core/self_improvement/weakness_detector.py",
    })

    def __init__(
        self,
        workspace_root: str | Path | None = None,
        candidates_root: str | Path | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.candidates_root = Path(
            candidates_root or (self.workspace_root / ".candidates")
        ).resolve()
        self.candidates_root.mkdir(parents=True, exist_ok=True)

    def create_candidate(
        self,
        target_subsystem: str,
        candidate_code: str,
        provenance: Mapping[str, Any] | None = None,
    ) -> CandidateArtifact:
        """
        Stage a new candidate in an isolated directory (.candidates/<candidate_id>/).
        Guarantees zero mutation to production files.
        """
        norm_target = self._validate_and_normalize_target(target_subsystem)

        # Baseline file must exist
        prod_file = self.workspace_root / norm_target
        if not prod_file.exists():
            raise FileNotFoundError(f"Production subsystem target not found: {norm_target}")

        base_content = prod_file.read_bytes()
        base_sha256 = hashlib.sha256(base_content).hexdigest()

        # Compute candidate hash
        code_bytes = candidate_code.encode("utf-8")
        cand_sha256 = hashlib.sha256(code_bytes).hexdigest()

        # Allocate unique candidate identity
        candidate_id = f"cand-subsys-{uuid.uuid4().hex[:12]}"
        candidate_dir = self.candidates_root / candidate_id
        if candidate_dir.exists():
            raise FileExistsError(f"Candidate directory already exists: {candidate_id}")

        self._safe_create_dir(candidate_dir)

        # Destination candidate file path
        target_filename = Path(norm_target).name
        candidate_file = candidate_dir / target_filename
        candidate_file.write_bytes(code_bytes)

        now = datetime.now(timezone.utc).isoformat()
        artifact = CandidateArtifact(
            candidate_id=candidate_id,
            target_subsystem=norm_target,
            candidate_sha256=cand_sha256,
            base_version_sha256=base_sha256,
            status=CandidateStatus.STAGED,
            workspace_dir=str(candidate_dir),
            candidate_file_path=str(candidate_file),
            created_at=now,
            updated_at=now,
            provenance=dict(provenance or {}),
            verification_history=(),
            approval_record={},
        )

        self._save_manifest(candidate_dir, artifact)
        return artifact

    def list_candidates(self, target_subsystem: str | None = None) -> list[CandidateArtifact]:
        """List all valid staged candidates, optionally filtered by target_subsystem."""
        candidates: list[CandidateArtifact] = []
        if not self.candidates_root.is_dir():
            return candidates

        for cand_dir in self.candidates_root.iterdir():
            if cand_dir.is_dir() and (cand_dir / "manifest.json").is_file():
                try:
                    artifact = self.get_candidate(cand_dir.name)
                    if target_subsystem is None or artifact.target_subsystem == target_subsystem:
                        candidates.append(artifact)
                except Exception:
                    continue

        candidates.sort(key=lambda a: a.created_at, reverse=True)
        return candidates

    def get_candidate(self, candidate_id: str) -> CandidateArtifact:
        """Load and verify an existing candidate artifact."""
        clean_id = self._sanitize_candidate_id(candidate_id)
        candidate_dir = self.candidates_root / clean_id
        manifest_file = candidate_dir / "manifest.json"

        if not manifest_file.exists():
            raise KeyError(f"Candidate not found: {candidate_id}")

        data = json.loads(manifest_file.read_text(encoding="utf-8"))
        artifact = CandidateArtifact(
            candidate_id=data["candidate_id"],
            target_subsystem=data["target_subsystem"],
            candidate_sha256=data["candidate_sha256"],
            base_version_sha256=data["base_version_sha256"],
            status=CandidateStatus(data["status"]),
            workspace_dir=data["workspace_dir"],
            candidate_file_path=data["candidate_file_path"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            provenance=data.get("provenance", {}),
            verification_history=tuple(data.get("verification_history", ())),
            approval_record=data.get("approval_record", {}),
        )

        # Immutability Check: verify file hash has not changed
        current_hash = self.compute_file_hash(Path(artifact.candidate_file_path))
        if current_hash != artifact.candidate_sha256:
            # File was tampered with or modified; invalidate immediately
            artifact = self._invalidate_candidate(
                artifact,
                f"Candidate code hash mismatch: expected {artifact.candidate_sha256}, got {current_hash}",
            )

        return artifact

    def update_verification_status(
        self,
        candidate_id: str,
        verification_result: Mapping[str, Any],
        passed: bool,
    ) -> CandidateArtifact:
        """
        Record verification result. Fails if candidate hash was tampered with.
        """
        artifact = self.get_candidate(candidate_id)
        if artifact.status == CandidateStatus.INVALIDATED:
            raise ValueError(f"Cannot verify invalidated candidate: {candidate_id}")

        # Re-check hash before recording verification
        current_hash = self.compute_file_hash(Path(artifact.candidate_file_path))
        if current_hash != artifact.candidate_sha256:
            return self._invalidate_candidate(
                artifact,
                "Hash altered during verification",
            )

        now = datetime.now(timezone.utc).isoformat()
        new_status = CandidateStatus.VERIFIED if passed else CandidateStatus.REJECTED
        history_entry = {
            "timestamp": now,
            "passed": passed,
            "details": dict(verification_result),
            "verified_hash": current_hash,
        }

        updated = CandidateArtifact(
            candidate_id=artifact.candidate_id,
            target_subsystem=artifact.target_subsystem,
            candidate_sha256=artifact.candidate_sha256,
            base_version_sha256=artifact.base_version_sha256,
            status=new_status,
            workspace_dir=artifact.workspace_dir,
            candidate_file_path=artifact.candidate_file_path,
            created_at=artifact.created_at,
            updated_at=now,
            provenance=artifact.provenance,
            verification_history=artifact.verification_history + (history_entry,),
            approval_record=artifact.approval_record,
        )

        self._save_manifest(Path(artifact.workspace_dir), updated)
        return updated

    def bind_approval(
        self,
        candidate_id: str,
        approval_authority: str,
        approval_reason: str,
        verification_certificate_id: str,
    ) -> CandidateArtifact:
        """
        Bind governance approval to the exact candidate artifact hash.
        Fails if status is not VERIFIED or if candidate hash was altered.
        """
        artifact = self.get_candidate(candidate_id)
        if artifact.status != CandidateStatus.VERIFIED:
            raise ValueError(
                f"Candidate {candidate_id} must be in '{CandidateStatus.VERIFIED.value}' status to receive approval, "
                f"currently '{artifact.status.value}'"
            )

        current_hash = self.compute_file_hash(Path(artifact.candidate_file_path))
        if current_hash != artifact.candidate_sha256:
            raise ValueError("Candidate artifact altered after verification; approval rejected")

        now = datetime.now(timezone.utc).isoformat()
        approval_entry = {
            "authority": approval_authority,
            "reason": approval_reason,
            "approved_at": now,
            "bound_sha256": current_hash,
            "verification_certificate_id": verification_certificate_id,
        }

        approved = CandidateArtifact(
            candidate_id=artifact.candidate_id,
            target_subsystem=artifact.target_subsystem,
            candidate_sha256=artifact.candidate_sha256,
            base_version_sha256=artifact.base_version_sha256,
            status=CandidateStatus.APPROVED,
            workspace_dir=artifact.workspace_dir,
            candidate_file_path=artifact.candidate_file_path,
            created_at=artifact.created_at,
            updated_at=now,
            provenance=artifact.provenance,
            verification_history=artifact.verification_history,
            approval_record=approval_entry,
        )

        self._save_manifest(Path(artifact.workspace_dir), approved)
        return approved

    def compute_file_hash(self, file_path: Path) -> str:
        """Calculate SHA-256 of file contents."""
        if not file_path.exists():
            return ""
        return hashlib.sha256(file_path.read_bytes()).hexdigest()

    def _validate_and_normalize_target(self, target_file: str) -> str:
        """Ensure target path has no traversal, is within workspace, and is on allowlist."""
        clean = str(target_file).replace("\\", "/").strip()
        if ".." in clean.split("/"):
            raise ValueError(f"Path traversal detected in target: {target_file}")

        # Check against allowlist
        if clean not in self.APPROVED_SUBSYSTEM_ALLOWLIST:
            raise PermissionError(
                f"Target subsystem '{clean}' is not in the Phase 3 approved subsystem allowlist: "
                f"{sorted(self.APPROVED_SUBSYSTEM_ALLOWLIST)}"
            )

        resolved_target = (self.workspace_root / clean).resolve()
        try:
            resolved_target.relative_to(self.workspace_root)
        except ValueError:
            raise ValueError(f"Target outside workspace root: {target_file}")

        return clean

    def _safe_create_dir(self, dir_path: Path) -> None:
        """Create directory ensuring no symlink or traversal escape."""
        resolved = dir_path.resolve()
        try:
            resolved.relative_to(self.candidates_root)
        except ValueError:
            raise ValueError(f"Attempted escape outside candidates root: {dir_path}")

        if dir_path.is_symlink():
            raise ValueError(f"Symlinks are not permitted in candidates root: {dir_path}")

        resolved.mkdir(parents=True, exist_ok=False)

    def _sanitize_candidate_id(self, candidate_id: str) -> str:
        clean = str(candidate_id).strip()
        if ".." in clean or "/" in clean or "\\" in clean:
            raise ValueError(f"Invalid candidate ID: {candidate_id}")
        return clean

    def _invalidate_candidate(self, artifact: CandidateArtifact, reason: str) -> CandidateArtifact:
        now = datetime.now(timezone.utc).isoformat()
        invalidated = CandidateArtifact(
            candidate_id=artifact.candidate_id,
            target_subsystem=artifact.target_subsystem,
            candidate_sha256=artifact.candidate_sha256,
            base_version_sha256=artifact.base_version_sha256,
            status=CandidateStatus.INVALIDATED,
            workspace_dir=artifact.workspace_dir,
            candidate_file_path=artifact.candidate_file_path,
            created_at=artifact.created_at,
            updated_at=now,
            provenance={**dict(artifact.provenance), "invalidation_reason": reason},
            verification_history=artifact.verification_history,
            approval_record={},  # Revoke any approval
        )
        self._save_manifest(Path(artifact.workspace_dir), invalidated)
        return invalidated

    def _save_manifest(self, candidate_dir: Path, artifact: CandidateArtifact) -> None:
        manifest_path = candidate_dir / "manifest.json"
        manifest_path.write_text(json.dumps(artifact.to_dict(), indent=2), encoding="utf-8")
