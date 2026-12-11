"""IMP-017 governed evolution lifecycle.

This module is intentionally independent from the existing EvolutionEngine and
SelfModifier. It provides the authority boundary that must be satisfied before
an evolution candidate can be promoted.

Experience/episodic records are read-only inputs and are never mutated here.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, Iterator, Mapping, Optional


class EvolutionState(str, Enum):
    CANDIDATE = "candidate"
    EXPERIMENT_CREATED = "experiment_created"
    SANDBOX_EXECUTION = "sandbox_execution"
    VALIDATED = "validated"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    SNAPSHOT_CREATED = "snapshot_created"
    PROMOTION_APPLY = "promotion_apply"
    PROMOTED = "promoted"
    POST_PROMOTION_MONITORING = "post_promotion_monitoring"
    ROLLBACK_REQUIRED = "rollback_required"
    ROLLED_BACK = "rolled_back"
    REJECTED = "rejected"


TERMINAL_STATES = {
    EvolutionState.REJECTED,
    EvolutionState.PROMOTED,
    EvolutionState.ROLLED_BACK,
}

# Experience/episodic paths are denied by policy. Keep this deliberately broad
# and prefix-based so a future storage layout cannot silently become writable.
IMMUTABLE_EXPERIENCE_PREFIXES = (
    ".nexora/learning_history.json",
    ".nexora/experience/",
    ".nexora/episodic/",
    "data/experience/",
    "data/episodic/",
)

DEFAULT_PROTECTED_PATHS = frozenset(
    {
        "main.py",
        "core/orchestrator.py",
        "automation/evolution_engine.py",
        "automation/evolution_governance.py",
        "core/config.py",
        "requirements.txt",
        "setup.py",
        ".gitignore",
        ".env",
    }
)


class GovernanceError(ValueError):
    """Raised when an evolution governance invariant is violated."""


@dataclass(frozen=True)
class ExperimentManifest:
    experiment_id: str
    target_file: str
    base_revision: str
    candidate_hash: str
    rationale: str
    created_at: str
    policy_version: str = "IMP-017.v1"


@dataclass(frozen=True)
class ValidationReceipt:
    experiment_id: str
    candidate_hash: str
    passed: bool
    evidence_hash: str
    completed_at: str
    checks: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ApprovalReceipt:
    experiment_id: str
    candidate_hash: str
    approved: bool
    approver: str
    approved_at: str
    policy_version: str = "IMP-017.v1"


@dataclass(frozen=True)
class PromotionReceipt:
    experiment_id: str
    candidate_hash: str
    snapshot_id: str
    source_revision: str
    changed_files: tuple[str, ...]
    promoted_at: str


@dataclass(frozen=True)
class RollbackReceipt:
    experiment_id: str
    snapshot_id: str
    reason: str
    restored: bool
    verified_at: str


@dataclass
class EvolutionExperiment:
    manifest: ExperimentManifest
    state: EvolutionState = EvolutionState.CANDIDATE
    validation: Optional[ValidationReceipt] = None
    approval: Optional[ApprovalReceipt] = None
    snapshot_id: Optional[str] = None
    promotion: Optional[PromotionReceipt] = None
    rollback: Optional[RollbackReceipt] = None


@dataclass(frozen=True)
class R45HMutationProvenance:
    """
    Durable provenance record for the R45-H self-improvement mutation path.

    This is historical provenance only. It does not authorize mutation and
    does not replace the mutation authority, verification executor, or
    promotion gate.
    """

    candidate_id: str
    verification_id: str
    target_file: str
    original_sha256: str
    backup_path: str
    promotion_result: Mapping[str, Any]
    rollback_result: Optional[Mapping[str, Any]]
    status: str
    recorded_at: str
    evidence_hash: str = ""
    proposal_id: str = ""
    reason: str = ""


class EvolutionGovernance:
    """Policy and state authority for IMP-017 evolution promotion."""

    def __init__(
        self,
        protected_paths: Iterable[str] = DEFAULT_PROTECTED_PATHS,
        immutable_experience_prefixes: Iterable[str] = IMMUTABLE_EXPERIENCE_PREFIXES,
        ledger_path: str = ".nexora/governance/evolution_ledger.jsonl",
        load_existing: bool = True,
    ) -> None:
        self.protected_paths = frozenset(
            self._normalize(p) for p in protected_paths
        )
        self.immutable_experience_prefixes = tuple(
            self._normalize_prefix(p)
            for p in immutable_experience_prefixes
        )
        self.ledger_path = Path(ledger_path)
        self.experiments: Dict[str, EvolutionExperiment] = {}
        self.r45h_mutation_provenance: list[R45HMutationProvenance] = []
        self._ledger_tail_hash = ""

        if load_existing and self.ledger_path.exists():
            self._load_ledger()

    @staticmethod
    def _normalize(path: str) -> str:
        return str(PurePosixPath(str(path).replace("\\", "/"))).lstrip("./")

    @staticmethod
    def _normalize_prefix(path: str) -> str:
        value = str(path).replace("\\", "/").lstrip("./")
        return value if value.endswith("/") else value

    @staticmethod
    def hash_content(content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    @staticmethod
    def hash_evidence(evidence: Mapping[str, Any]) -> str:
        payload = json.dumps(evidence, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _receipt_to_dict(receipt: Any) -> Optional[Dict[str, Any]]:
        if receipt is None:
            return None

        data = asdict(receipt)

        if isinstance(data.get("changed_files"), tuple):
            data["changed_files"] = list(data["changed_files"])

        return data

    @classmethod
    def _experiment_to_dict(
        cls,
        experiment: EvolutionExperiment,
    ) -> Dict[str, Any]:
        return {
            "manifest": asdict(experiment.manifest),
            "state": experiment.state.value,
            "validation": cls._receipt_to_dict(experiment.validation),
            "approval": cls._receipt_to_dict(experiment.approval),
            "snapshot_id": experiment.snapshot_id,
            "promotion": cls._receipt_to_dict(experiment.promotion),
            "rollback": cls._receipt_to_dict(experiment.rollback),
        }

    @staticmethod
    def _experiment_from_dict(
        data: Mapping[str, Any],
    ) -> EvolutionExperiment:
        manifest = ExperimentManifest(**data["manifest"])

        validation_data = data.get("validation")
        approval_data = data.get("approval")
        promotion_data = data.get("promotion")
        rollback_data = data.get("rollback")

        validation = (
            ValidationReceipt(**validation_data)
            if validation_data is not None
            else None
        )

        approval = (
            ApprovalReceipt(**approval_data)
            if approval_data is not None
            else None
        )

        promotion = None
        if promotion_data is not None:
            promotion_data = dict(promotion_data)
            promotion_data["changed_files"] = tuple(
                promotion_data["changed_files"]
            )
            promotion = PromotionReceipt(**promotion_data)

        rollback = (
            RollbackReceipt(**rollback_data)
            if rollback_data is not None
            else None
        )

        return EvolutionExperiment(
            manifest=manifest,
            state=EvolutionState(data["state"]),
            validation=validation,
            approval=approval,
            snapshot_id=data.get("snapshot_id"),
            promotion=promotion,
            rollback=rollback,
        )

    @contextmanager
    def _ledger_lock(self) -> Iterator[None]:
        """Serialize ledger writers across independent OS processes."""
        self.ledger_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        lock_path = self.ledger_path.with_name(
            self.ledger_path.name + ".lock"
        )

        with lock_path.open("a+", encoding="utf-8") as lock_handle:
            if os.name == "nt":
                import msvcrt

                # msvcrt.locking() requires an existing byte to lock.
                lock_handle.seek(0, os.SEEK_END)
                if lock_handle.tell() == 0:
                    lock_handle.write("0")
                    lock_handle.flush()
                lock_handle.seek(0)

                try:
                    msvcrt.locking(lock_handle.fileno(), msvcrt.LK_LOCK, 1)
                    yield
                finally:
                    lock_handle.seek(0)
                    msvcrt.locking(
                        lock_handle.fileno(),
                        msvcrt.LK_UNLCK,
                        1,
                    )
            else:
                import fcntl

                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)

    def _read_authoritative_tail_hash(self) -> str:
        """Read and verify the current ledger tail without mutating state."""
        if not self.ledger_path.exists():
            return ""

        previous_hash = ""

        with self.ledger_path.open(
            "r",
            encoding="utf-8",
        ) as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue

                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise GovernanceError(
                        f"Governance ledger is invalid JSON at line {line_number}"
                    ) from exc

                event_hash = record.pop("event_hash", None)
                expected_previous = record.get(
                    "previous_hash",
                    "",
                )

                if expected_previous != previous_hash:
                    raise GovernanceError(
                        f"Governance ledger chain broken at line {line_number}"
                    )

                canonical = json.dumps(
                    record,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                )

                calculated = hashlib.sha256(
                    (
                        previous_hash + "|" + canonical
                    ).encode("utf-8")
                ).hexdigest()

                if event_hash != calculated:
                    raise GovernanceError(
                        f"Governance ledger integrity failure at line {line_number}"
                    )

                previous_hash = event_hash

        return previous_hash

    def _append_ledger_event(
        self,
        action: str,
        experiment: EvolutionExperiment,
    ) -> None:
        self.ledger_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with self._ledger_lock():
            authoritative_tail = self._read_authoritative_tail_hash()

            payload = {
                "action": action,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
                "experiment": self._experiment_to_dict(experiment),
                "previous_hash": authoritative_tail,
            }

            canonical = json.dumps(
                payload,
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            )

            event_hash = hashlib.sha256(
                (
                    authoritative_tail + "|" + canonical
                ).encode("utf-8")
            ).hexdigest()

            record = dict(payload)
            record["event_hash"] = event_hash

            with self.ledger_path.open(
                "a",
                encoding="utf-8",
            ) as handle:
                handle.write(
                    json.dumps(
                        record,
                        sort_keys=True,
                        separators=(",", ":"),
                        default=str,
                    )
                    + "\n"
                )
                handle.flush()
                os.fsync(handle.fileno())

            self._ledger_tail_hash = event_hash

    def _load_ledger(self) -> None:
        previous_hash = ""

        with self.ledger_path.open(
            "r",
            encoding="utf-8",
        ) as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue

                record = json.loads(line)

                event_hash = record.pop("event_hash", None)
                expected_previous = record.get(
                    "previous_hash",
                    "",
                )

                if expected_previous != previous_hash:
                    raise GovernanceError(
                        f"Governance ledger chain broken at line {line_number}"
                    )

                canonical = json.dumps(
                    record,
                    sort_keys=True,
                    separators=(",", ":"),
                    default=str,
                )

                calculated = hashlib.sha256(
                    (
                        previous_hash + "|" + canonical
                    ).encode("utf-8")
                ).hexdigest()

                if event_hash != calculated:
                    raise GovernanceError(
                        f"Governance ledger integrity failure at line {line_number}"
                    )

                action = record.get("action")

                if action == "r45h_mutation_provenance":
                    provenance_data = record.get(
                        "r45h_mutation_provenance"
                    )

                    if not isinstance(
                        provenance_data,
                        Mapping,
                    ):
                        raise GovernanceError(
                            f"Invalid R45-H provenance record at line {line_number}"
                        )

                    self.r45h_mutation_provenance.append(
                        R45HMutationProvenance(
                            candidate_id=str(
                                provenance_data["candidate_id"]
                            ),
                            verification_id=str(
                                provenance_data["verification_id"]
                            ),
                            target_file=str(
                                provenance_data["target_file"]
                            ),
                            original_sha256=str(
                                provenance_data["original_sha256"]
                            ),
                            backup_path=str(
                                provenance_data["backup_path"]
                            ),
                            promotion_result=dict(
                                provenance_data.get(
                                    "promotion_result",
                                    {},
                                )
                            ),
                            rollback_result=(
                                dict(
                                    provenance_data["rollback_result"]
                                )
                                if provenance_data.get(
                                    "rollback_result"
                                ) is not None
                                else None
                            ),
                            status=str(
                                provenance_data["status"]
                            ),
                            recorded_at=str(
                                provenance_data["recorded_at"]
                            ),
                            evidence_hash=str(
                                provenance_data.get(
                                    "evidence_hash",
                                    "",
                                )
                            ),
                            proposal_id=str(
                                provenance_data.get(
                                    "proposal_id",
                                    "",
                                )
                            ),
                            reason=str(
                                provenance_data.get(
                                    "reason",
                                    "",
                                )
                            ),
                        )
                    )

                    previous_hash = event_hash
                    continue

                experiment = self._experiment_from_dict(
                    record["experiment"]
                )

                self.experiments[
                    experiment.manifest.experiment_id
                ] = experiment

                previous_hash = event_hash

        self._ledger_tail_hash = previous_hash

    def record_r45h_mutation_provenance(
        self,
        *,
        candidate_id: str,
        verification_id: str,
        target_file: str,
        original_sha256: str,
        backup_path: str,
        promotion_result: Mapping[str, Any],
        rollback_result: Optional[Mapping[str, Any]],
        status: str,
        evidence: Optional[Mapping[str, Any]] = None,
        proposal_id: str = "",
        reason: str = "",
    ) -> R45HMutationProvenance:
        """
        Persist one authoritative R45-H mutation provenance event.

        This method records history only. It cannot authorize, perform, or
        roll back a mutation.
        """

        candidate_id = str(candidate_id).strip()
        verification_id = str(verification_id).strip()
        target_file = str(target_file).strip()
        original_sha256 = str(original_sha256).strip()
        backup_path = str(backup_path).strip()
        status = str(status).strip()

        if not candidate_id:
            raise GovernanceError(
                "R45-H provenance requires candidate_id"
            )

        if not verification_id:
            raise GovernanceError(
                "R45-H provenance requires verification_id"
            )

        if not target_file:
            raise GovernanceError(
                "R45-H provenance requires target_file"
            )

        if not original_sha256:
            raise GovernanceError(
                "R45-H provenance requires original_sha256"
            )

        if not backup_path:
            raise GovernanceError(
                "R45-H provenance requires backup_path"
            )

        if not isinstance(promotion_result, Mapping):
            raise GovernanceError(
                "R45-H promotion_result must be a mapping"
            )

        if rollback_result is not None and not isinstance(
            rollback_result,
            Mapping,
        ):
            raise GovernanceError(
                "R45-H rollback_result must be a mapping"
            )

        recorded_at = datetime.now(timezone.utc).isoformat()

        evidence_hash = (
            self.hash_evidence(evidence)
            if isinstance(evidence, Mapping)
            else ""
        )

        provenance = R45HMutationProvenance(
            candidate_id=candidate_id,
            verification_id=verification_id,
            target_file=target_file,
            original_sha256=original_sha256,
            backup_path=backup_path,
            promotion_result=dict(promotion_result),
            rollback_result=(
                dict(rollback_result)
                if rollback_result is not None
                else None
            ),
            status=status,
            recorded_at=recorded_at,
            evidence_hash=evidence_hash,
            proposal_id=str(proposal_id),
            reason=str(reason),
        )

        self.ledger_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with self._ledger_lock():
            authoritative_tail = (
                self._read_authoritative_tail_hash()
            )

            payload = {
                "action": "r45h_mutation_provenance",
                "recorded_at": recorded_at,
                "r45h_mutation_provenance": asdict(
                    provenance
                ),
                "previous_hash": authoritative_tail,
            }

            canonical = json.dumps(
                payload,
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            )

            event_hash = hashlib.sha256(
                (
                    authoritative_tail
                    + "|"
                    + canonical
                ).encode("utf-8")
            ).hexdigest()

            record = dict(payload)
            record["event_hash"] = event_hash

            with self.ledger_path.open(
                "a",
                encoding="utf-8",
            ) as handle:
                handle.write(
                    json.dumps(
                        record,
                        sort_keys=True,
                        separators=(",", ":"),
                        default=str,
                    )
                    + "\n"
                )
                handle.flush()
                os.fsync(handle.fileno())

            self._ledger_tail_hash = event_hash

        self.r45h_mutation_provenance.append(
            provenance
        )

        return provenance


    def assert_target_allowed(self, target_file: str) -> None:
        target = self._normalize(target_file)
        if not target or target == ".":
            raise GovernanceError("Evolution target must identify a file")
        if target in self.protected_paths:
            raise GovernanceError(f"Protected evolution target denied: {target}")
        for prefix in self.immutable_experience_prefixes:
            if target == prefix.rstrip("/") or target.startswith(prefix):
                raise GovernanceError(f"Immutable experience/episodic target denied: {target}")

    def create_experiment(
        self,
        experiment_id: str,
        target_file: str,
        base_revision: str,
        candidate_content: str,
        rationale: str,
    ) -> EvolutionExperiment:
        """Create a candidate and bind its exact content hash."""
        if experiment_id in self.experiments:
            raise GovernanceError(f"Experiment already exists: {experiment_id}")
        self.assert_target_allowed(target_file)
        if not base_revision:
            raise GovernanceError("Known-good base revision is required")
        if not candidate_content:
            raise GovernanceError("Candidate content cannot be empty")
        if not rationale.strip():
            raise GovernanceError("Experiment rationale is required")

        manifest = ExperimentManifest(
            experiment_id=experiment_id,
            target_file=self._normalize(target_file),
            base_revision=base_revision,
            candidate_hash=self.hash_content(candidate_content),
            rationale=rationale.strip(),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        experiment = EvolutionExperiment(manifest=manifest, state=EvolutionState.EXPERIMENT_CREATED)
        self.experiments[experiment_id] = experiment
        self._append_ledger_event("experiment_created", experiment)
        return experiment

    def begin_sandbox(self, experiment_id: str) -> None:
        experiment = self._get(experiment_id)
        self._transition(
            experiment_id,
            EvolutionState.SANDBOX_EXECUTION,
        )
        self._append_ledger_event(
            "sandbox_started",
            experiment,
        )

    def record_validation(self, receipt: ValidationReceipt) -> None:
        experiment = self._get(receipt.experiment_id)
        self._require_state(experiment, EvolutionState.SANDBOX_EXECUTION)
        self._require_hash(experiment, receipt.candidate_hash)
        if not receipt.passed:
            experiment.validation = receipt
            experiment.state = EvolutionState.REJECTED
            self._append_ledger_event(
                "validation_rejected",
                experiment,
            )
            return
        experiment.validation = receipt
        experiment.state = EvolutionState.VALIDATED
        experiment.state = EvolutionState.AWAITING_APPROVAL
        self._append_ledger_event(
            "validation_recorded",
            experiment,
        )

    def record_approval(self, receipt: ApprovalReceipt) -> None:
        experiment = self._get(receipt.experiment_id)
        self._require_state(experiment, EvolutionState.AWAITING_APPROVAL)
        self._require_hash(experiment, receipt.candidate_hash)
        if not receipt.approved:
            experiment.approval = receipt
            experiment.state = EvolutionState.REJECTED
            self._append_ledger_event(
                "approval_rejected",
                experiment,
            )
            return
        if not receipt.approver.strip():
            raise GovernanceError("Explicit approver identity is required")
        experiment.approval = receipt
        experiment.state = EvolutionState.APPROVED
        self._append_ledger_event(
            "approval_recorded",
            experiment,
        )

    def record_snapshot(self, experiment_id: str, snapshot_id: str) -> None:
        experiment = self._get(experiment_id)
        self._require_state(experiment, EvolutionState.APPROVED)

        if not snapshot_id.strip():
            raise GovernanceError("Pre-promotion snapshot ID is required")

        if experiment.snapshot_id is not None:
            raise GovernanceError("Pre-promotion snapshot is already bound")

        experiment.snapshot_id = snapshot_id
        experiment.state = EvolutionState.SNAPSHOT_CREATED
        self._append_ledger_event(
            "snapshot_created",
            experiment,
        )

    def begin_promotion(self, experiment_id: str, candidate_content: str, snapshot_id: str) -> None:
        experiment = self._get(experiment_id)
        self._require_state(experiment, EvolutionState.SNAPSHOT_CREATED)
        self._require_hash(experiment, self.hash_content(candidate_content))
        self._require_snapshot(experiment, snapshot_id)
        experiment.state = EvolutionState.PROMOTION_APPLY
        self._append_ledger_event(
            "promotion_started",
            experiment,
        )

    def record_promotion(self, receipt: PromotionReceipt) -> None:
        experiment = self._get(receipt.experiment_id)
        self._require_state(experiment, EvolutionState.PROMOTION_APPLY)
        self._require_hash(experiment, receipt.candidate_hash)
        self._require_snapshot(experiment, receipt.snapshot_id)

        if not receipt.changed_files:
            raise GovernanceError("Promotion receipt must contain changed files")
        for path in receipt.changed_files:
            self.assert_target_allowed(path)
        experiment.promotion = receipt
        experiment.state = EvolutionState.PROMOTED
        experiment.state = EvolutionState.POST_PROMOTION_MONITORING
        self._append_ledger_event(
            "promotion_recorded",
            experiment,
        )

    def require_rollback(self, experiment_id: str, reason: str) -> None:
        experiment = self._get(experiment_id)
        if experiment.state not in {
            EvolutionState.PROMOTED,
            EvolutionState.POST_PROMOTION_MONITORING,
            EvolutionState.PROMOTION_APPLY,
        }:
            raise GovernanceError(f"Rollback cannot start from {experiment.state.value}")
        if not reason.strip():
            raise GovernanceError("Rollback reason is required")
        experiment.state = EvolutionState.ROLLBACK_REQUIRED
        self._append_ledger_event(
            "rollback_required",
            experiment,
        )

    def record_rollback(self, receipt: RollbackReceipt) -> None:
        experiment = self._get(receipt.experiment_id)
        self._require_state(experiment, EvolutionState.ROLLBACK_REQUIRED)
        self._require_snapshot(experiment, receipt.snapshot_id)

        if not receipt.restored:
            raise GovernanceError("Failed rollback cannot be marked restored")

        experiment.rollback = receipt
        experiment.state = EvolutionState.ROLLED_BACK
        self._append_ledger_event(
            "rollback_recorded",
            experiment,
        )

    def export_state(self, experiment_id: str) -> Dict[str, Any]:
        experiment = self._get(experiment_id)
        return asdict(experiment)

    def _get(self, experiment_id: str) -> EvolutionExperiment:
        try:
            return self.experiments[experiment_id]
        except KeyError as exc:
            raise GovernanceError(f"Unknown experiment: {experiment_id}") from exc

    @staticmethod
    def _require_state(experiment: EvolutionExperiment, expected: EvolutionState) -> None:
        if experiment.state != expected:
            raise GovernanceError(
                f"Invalid transition from {experiment.state.value}; expected {expected.value}"
            )

    @staticmethod
    def _require_hash(experiment: EvolutionExperiment, candidate_hash: str) -> None:
        if candidate_hash != experiment.manifest.candidate_hash:
            raise GovernanceError("Candidate hash mismatch: content changed after validation")

    @staticmethod
    def _require_snapshot(experiment: EvolutionExperiment, snapshot_id: str) -> None:
        if not experiment.snapshot_id or experiment.snapshot_id != snapshot_id:
            raise GovernanceError("Snapshot identity mismatch")

    def _transition(self, experiment_id: str, new_state: EvolutionState) -> None:
        experiment = self._get(experiment_id)
        allowed = {
            EvolutionState.EXPERIMENT_CREATED: EvolutionState.SANDBOX_EXECUTION,
        }
        if allowed.get(experiment.state) != new_state:
            raise GovernanceError(
                f"Invalid transition {experiment.state.value} -> {new_state.value}"
            )
        experiment.state = new_state
