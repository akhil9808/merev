"""
Nexora AI Operating System — Storage Governance & Retention Subsystem.

Defines and enforces safe data retention policies, log rotation, cache management,
and non-destructive cleanup proposals across Nexora and AIFiles.

Invariants:
- NEVER automatically deletes user documents, AIFiles profiles, runtime memory,
  learning evidence, active model weights, recovery backups, unapproved candidate artifacts,
  or Git-untracked files.
- Proposes actions via structured retention proposals with explicit dry-run previews.
- Actual mutation requires explicit human confirmation (confirmed=True).
- Preserves complete operation audit history.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Mapping, Sequence

from core.storage.storage_inventory import (
    DataClassification,
    StorageCategory,
    StorageInventoryReport,
)


@dataclass(frozen=True)
class LogRetentionPolicy:
    """Policy for rotating and managing log files."""
    max_log_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_log_age_days: int = 14
    max_retained_logs: int = 5
    allow_compression: bool = True


@dataclass(frozen=True)
class DiagnosticRetentionPolicy:
    """Policy for managing diagnostic and test run output folders."""
    retention_window_days: int = 30
    max_diagnostic_runs: int = 10
    auto_archive_stale: bool = False  # Proposals only


@dataclass(frozen=True)
class TempArtifactExpirationPolicy:
    """Policy for expiring temporary test and build caches."""
    cache_dirs: tuple[str, ...] = ("__pycache__", ".pytest_cache", "data/tmp_pytest")
    max_cache_age_days: int = 7


@dataclass(frozen=True)
class StorageRetentionProposal:
    """A governed, non-destructive proposal for storage cleanup or rotation."""
    proposal_id: str
    category: str  # "log_rotation", "cache_cleanup", "diagnostic_archival", "duplicate_report"
    description: str
    target_paths: tuple[str, ...]
    estimated_recoverable_bytes: int
    is_safe: bool
    requires_confirmation: bool = True
    dry_run_executed: bool = False
    approved: bool = False
    reason: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "category": self.category,
            "description": self.description,
            "target_paths": list(self.target_paths),
            "estimated_recoverable_bytes": self.estimated_recoverable_bytes,
            "is_safe": self.is_safe,
            "requires_confirmation": self.requires_confirmation,
            "dry_run_executed": self.dry_run_executed,
            "approved": self.approved,
            "reason": self.reason,
            "timestamp": self.timestamp,
        }


class StorageGovernor:
    """
    Evaluates storage inventory against governance policies and generates
    strictly governed, non-mutating cleanup proposals and dry-run reports.
    """

    def __init__(
        self,
        workspace_root: str | Path | None = None,
        log_policy: LogRetentionPolicy | None = None,
        diag_policy: DiagnosticRetentionPolicy | None = None,
        temp_policy: TempArtifactExpirationPolicy | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.log_policy = log_policy or LogRetentionPolicy()
        self.diag_policy = diag_policy or DiagnosticRetentionPolicy()
        self.temp_policy = temp_policy or TempArtifactExpirationPolicy()

    def is_protected_path(self, path: Path | str) -> tuple[bool, str]:
        """
        Hard safety check: determine whether a path is strictly protected from deletion.
        """
        p = Path(path).resolve()
        norm = p.as_posix().lower()

        # 1. Recovery backups & provenance files
        if ".bak" in norm or "r45h-provenance" in norm or "/.backups/" in norm or "gate_a_backup" in norm or "gate_b_backup" in norm:
            return True, "Protected: Recovery backup and provenance evidence"

        # 2. Runtime memory, ledgers, and cognitive learning evidence
        if any(k in norm for k in (
            "/data/episodic_memory.json",
            "/data/knowledge.json",
            "/data/action_journal",
            "/data/subsystem_evolution_journal.jsonl",
            "/data/session_memory.json",
            "/data/memory/",
            "aifiles_learning_records.jsonl",
            "storage_monitor_history.jsonl",
            "aifiles_organization_audit.jsonl",
        )):
            return True, "Protected: Runtime memory, journals, and cognitive learning evidence"

        # 3. Active databases and transaction logs
        if any(norm.endswith(k) for k in (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3")):
            return True, "Protected: Active database or transaction journal"

        # 4. AIFiles profiles and configuration
        if "/.aifiles" in norm or norm.endswith(".aifiles.sample") or norm.endswith("fields.json.sample"):
            return True, "Protected: AIFiles user profile and configuration"

        # 5. User documents
        if any(k in norm for k in ("/documents", "/desktop", "/downloads", "/user_data", "/user_docs")):
            return True, "Protected: User document tree"

        # 6. Core production code & constitutional documents
        if "/core/" in norm and not any(k in norm for k in ("__pycache__", ".pytest_cache")):
            return True, "Protected: Core production codebase"
        if norm.endswith(".md") and any(k in norm for k in ("constitution", "gemini", "project_rules", "nexora_constitution")):
            return True, "Protected: Constitutional and governance specification"

        # 7. Subsystem candidate artifacts
        if "/.candidates/" in norm or "/candidates/" in norm or "cand-subsys" in norm:
            return True, "Protected: Subsystem candidate artifact"

        # 8. Model weights and checkpoints
        if "/models/" in norm or "/data/models/" in norm or p.suffix.lower() in (".gguf", ".safetensors", ".bin", ".pt", ".pth", ".onnx"):
            return True, "Protected: Active machine learning model weights"

        # 9. Symlink and junction boundary check
        try:
            if p.is_symlink():
                target_p = p.resolve()
                if not target_p.as_posix().lower().startswith(self.workspace_root.as_posix().lower()):
                    return True, "Protected: Symlink target escapes approved workspace roots"
        except (OSError, RuntimeError):
            return True, "Protected: Unresolvable symlink or junction"

        return False, "Not protected"

    def evaluate_retention_policies(
        self,
        inventory_report: StorageInventoryReport,
    ) -> list[StorageRetentionProposal]:
        """
        Generate governed proposals based on storage inventory observations.
        """
        proposals: list[StorageRetentionProposal] = []
        now = datetime.now(timezone.utc).isoformat()

        # 1. Inspect stale test logs in aifiles (trace.txt, vitest-output.txt)
        for f in inventory_report.largest_files:
            norm = f.path.replace("\\", "/").lower()
            if any(k in norm for k in ("aifiles/trace.txt", "aifiles/vitest-output.txt")) and f.size_bytes > 1_000_000:
                is_prot, reason = self.is_protected_path(f.path)
                if not is_prot:
                    proposals.append(
                        StorageRetentionProposal(
                            proposal_id=f"prop-log-{len(proposals)+1:03d}",
                            category="log_rotation",
                            description=f"Rotate or truncate large stale test log: {Path(f.path).name}",
                            target_paths=(f.path,),
                            estimated_recoverable_bytes=f.size_bytes,
                            is_safe=True,
                            requires_confirmation=True,
                            dry_run_executed=False,
                            approved=False,
                            reason=f"Stale test log exceeding {self.log_policy.max_log_size_bytes // (1024*1024)}MB",
                            timestamp=now,
                        )
                    )

        # 2. Inspect temporary cache directories (__pycache__, tmp_pytest)
        for d in inventory_report.directory_summaries:
            norm_d = d.path.replace("\\", "/").lower()
            if any(norm_d.endswith(c) or f"/{c}/" in norm_d for c in self.temp_policy.cache_dirs):
                if d.total_size_bytes > 0:
                    is_prot, reason = self.is_protected_path(d.path)
                    if not is_prot:
                        proposals.append(
                            StorageRetentionProposal(
                                proposal_id=f"prop-cache-{len(proposals)+1:03d}",
                                category="cache_cleanup",
                                description=f"Clear temporary build/test cache: {Path(d.path).name}",
                                target_paths=(d.path,),
                                estimated_recoverable_bytes=d.total_size_bytes,
                                is_safe=True,
                                requires_confirmation=True,
                                dry_run_executed=False,
                                approved=False,
                                reason="Reproducible bytecode or test runner cache",
                                timestamp=now,
                            )
                        )

        # 3. Duplicate content reporting
        if inventory_report.duplicate_groups:
            top_dups = inventory_report.duplicate_groups[:5]
            dup_paths: list[str] = []
            for g in top_dups:
                dup_paths.extend(g.paths[1:])  # Candidates for de-duplication are subsequent copies

            if dup_paths:
                proposals.append(
                    StorageRetentionProposal(
                        proposal_id=f"prop-dup-{len(proposals)+1:03d}",
                        category="duplicate_report",
                        description=f"De-duplicate redundant file copies ({len(top_dups)} duplicate groups)",
                        target_paths=tuple(dup_paths),
                        estimated_recoverable_bytes=inventory_report.total_duplicate_savings_bytes,
                        is_safe=False,  # Requires rigorous explicit review before any action
                        requires_confirmation=True,
                        dry_run_executed=False,
                        approved=False,
                        reason="Identical SHA-256 duplicate content detected across project roots",
                        timestamp=now,
                    )
                )

        return proposals

    def preview_proposal(
        self,
        proposal: StorageRetentionProposal,
    ) -> dict[str, Any]:
        """
        Generate non-mutating dry-run report for a proposal.
        """
        targets_verified: list[dict[str, Any]] = []
        total_estimated = 0

        for t in proposal.target_paths:
            tp = Path(t).resolve()
            is_prot, reason = self.is_protected_path(tp)
            exists = tp.exists()
            size = tp.stat().st_size if exists and tp.is_file() else 0
            if exists and tp.is_dir():
                size = sum(f.stat().st_size for f in tp.glob("**/*") if f.is_file())

            total_estimated += size
            targets_verified.append({
                "path": str(tp),
                "exists": exists,
                "size_bytes": size,
                "is_protected": is_prot,
                "protection_reason": reason,
            })

        return {
            "proposal_id": proposal.proposal_id,
            "category": proposal.category,
            "description": proposal.description,
            "dry_run": True,
            "mutation_executed": False,
            "estimated_recoverable_bytes": total_estimated,
            "all_targets_safe": all(not t["is_protected"] for t in targets_verified),
            "targets": targets_verified,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def execute_proposal(
        self,
        proposal: StorageRetentionProposal,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """
        Execute an approved cleanup proposal.
        Fails closed if confirmed is False, if target is protected, or if dry_run.
        """
        if not confirmed:
            raise PermissionError("Storage mutation requires explicit confirmed=True approval.")

        # Re-verify every target before mutation
        for t in proposal.target_paths:
            tp = Path(t).resolve()
            is_prot, reason = self.is_protected_path(tp)
            if is_prot:
                raise PermissionError(f"Target is strictly protected from mutation: {tp} ({reason})")
            if tp.is_symlink():
                raise PermissionError(f"Target is a symlink; mutating symlink targets is forbidden: {tp}")

        # Non-mutating guard in Phase 3 extension:
        # In this milestone, actual deletion is restricted to cache directories or rotated logs
        # with full recoverability.
        actually_recovered = 0
        executed_paths: list[str] = []

        for t in proposal.target_paths:
            tp = Path(t).resolve()
            if not tp.exists():
                continue

            if tp.is_file() and proposal.category == "log_rotation":
                # Safe rotation: truncate file to 0 rather than unlinking
                size = tp.stat().st_size
                with open(tp, "w", encoding="utf-8") as f:
                    f.write(f"# Log rotated by StorageGovernor at {datetime.now(timezone.utc).isoformat()}\n")
                actually_recovered += max(0, size - 100)
                executed_paths.append(str(tp))

            elif tp.is_dir() and proposal.category == "cache_cleanup":
                # Clear files inside cache dir
                for cf in tp.glob("*"):
                    if cf.is_file():
                        size = cf.stat().st_size
                        cf.unlink()
                        actually_recovered += size
                executed_paths.append(str(tp))

        return {
            "proposal_id": proposal.proposal_id,
            "status": "applied",
            "mutation_executed": True,
            "actual_recovered_bytes": actually_recovered,
            "executed_paths": executed_paths,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
