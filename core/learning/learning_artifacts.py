from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal, Mapping


ArtifactType = Literal[
    "observation",
    "principle",
    "strategy",
    "skill",
]

OutcomeStatus = Literal[
    "success",
    "failure",
    "partial",
    "neutral",
    "unknown",
]

MemoryOperation = Literal[
    "create",
    "merge",
    "update",
    "supersede",
    "deprecate",
    "delete",
    "noop",
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _tuple_strings(values: Any) -> tuple[str, ...]:
    if values is None:
        return ()

    if isinstance(values, str):
        value = values.strip()
        return (value,) if value else ()

    try:
        return tuple(
            value
            for value in (
                str(item).strip()
                for item in values
            )
            if value
        )
    except TypeError:
        value = str(values).strip()
        return (value,) if value else ()


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass(frozen=True)
class OutcomeRecord:
    """
    Canonical result of an execution.

    This records what happened.
    It does not decide what should be learned.
    """

    outcome_id: str
    status: OutcomeStatus
    goal_satisfied: bool
    summary: str = ""
    failure_reason: str | None = None
    evidence_ids: tuple[str, ...] = ()
    quality_score: float | None = None
    confidence_score: float | None = None
    created_at: str = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        if not _clean(self.outcome_id):
            raise ValueError("outcome_id must be non-empty")

        if self.status not in {
            "success",
            "failure",
            "partial",
            "neutral",
            "unknown",
        }:
            raise ValueError(f"invalid outcome status: {self.status}")

        if self.quality_score is not None:
            object.__setattr__(
                self,
                "quality_score",
                _clamp(self.quality_score),
            )

        if self.confidence_score is not None:
            object.__setattr__(
                self,
                "confidence_score",
                _clamp(self.confidence_score),
            )

        object.__setattr__(
            self,
            "evidence_ids",
            _tuple_strings(self.evidence_ids),
        )


@dataclass(frozen=True)
class ExperienceRecord:
    """
    Canonical representation of one actual Nexora experience.

    Experience is evidence of what happened.
    It is NOT automatically a durable learning artifact.
    """

    experience_id: str
    task_id: str
    goal: str

    context: Mapping[str, Any] = field(default_factory=dict)
    state: Mapping[str, Any] = field(default_factory=dict)

    actions: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()

    retrieved_memory_ids: tuple[str, ...] = ()
    selected_artifact_ids: tuple[str, ...] = ()

    outcome: OutcomeRecord | None = None

    observations: tuple[str, ...] = ()
    execution_trace_ids: tuple[str, ...] = ()

    environment_fingerprint: str | None = None

    created_at: str = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        if not _clean(self.experience_id):
            raise ValueError("experience_id must be non-empty")

        if not _clean(self.task_id):
            raise ValueError("task_id must be non-empty")

        if not _clean(self.goal):
            raise ValueError("goal must be non-empty")

        object.__setattr__(
            self,
            "context",
            dict(self.context or {}),
        )

        object.__setattr__(
            self,
            "state",
            dict(self.state or {}),
        )

        object.__setattr__(
            self,
            "actions",
            _tuple_strings(self.actions),
        )

        object.__setattr__(
            self,
            "tools",
            _tuple_strings(self.tools),
        )

        object.__setattr__(
            self,
            "retrieved_memory_ids",
            _tuple_strings(self.retrieved_memory_ids),
        )

        object.__setattr__(
            self,
            "selected_artifact_ids",
            _tuple_strings(self.selected_artifact_ids),
        )

        object.__setattr__(
            self,
            "observations",
            _tuple_strings(self.observations),
        )

        object.__setattr__(
            self,
            "execution_trace_ids",
            _tuple_strings(self.execution_trace_ids),
        )

        if self.environment_fingerprint is not None:
            fingerprint = _clean(self.environment_fingerprint)
            object.__setattr__(
                self,
                "environment_fingerprint",
                fingerprint or None,
            )


@dataclass(frozen=True)
class MemoryUseRecord:
    """
    Records that a learning artifact was retrieved and/or used.

    This is the bridge between retrieval and future utility learning.
    """

    use_id: str
    artifact_id: str

    experience_id: str | None = None

    retrieved: bool = False
    injected: bool = False
    referenced: bool = False
    influenced_action: bool = False

    context_match_score: float | None = None

    created_at: str = field(default_factory=_utc_now)

    def __post_init__(self) -> None:
        if not _clean(self.use_id):
            raise ValueError("use_id must be non-empty")

        if not _clean(self.artifact_id):
            raise ValueError("artifact_id must be non-empty")

        if self.experience_id is not None:
            value = _clean(self.experience_id)
            object.__setattr__(
                self,
                "experience_id",
                value or None,
            )

        if self.context_match_score is not None:
            object.__setattr__(
                self,
                "context_match_score",
                _clamp(self.context_match_score),
            )


@dataclass(frozen=True)
class LearningArtifact:
    """
    Canonical reusable learning artifact.

    This is the distilled result of experience.
    It is not automatically approved or promoted.
    """

    artifact_id: str
    artifact_type: ArtifactType

    principle: str

    strategy: str = ""

    task_class: str | None = None
    conditions: tuple[str, ...] = ()
    applicability: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()

    expected_outcome: str = ""
    failure_warnings: tuple[str, ...] = ()

    source_experience_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()

    confidence: float = 0.0

    # Historical evidence used to derive this artifact.
    #
    # These counters describe the experiences that produced the
    # artifact. They are deliberately separate from application
    # counters, which describe actual use of the artifact after
    # creation.
    historical_sample_count: int = 0
    historical_success_count: int = 0
    historical_failure_count: int = 0

    # Post-creation artifact application history.
    retrieval_count: int = 0
    application_count: int = 0
    success_count: int = 0
    failure_count: int = 0

    utility: float = 0.0

    status: str = "candidate"

    version: int = 1
    supersedes_artifact_id: str | None = None

    created_at: str = field(default_factory=_utc_now)
    last_used_at: str | None = None
    last_validated_at: str | None = None

    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _clean(self.artifact_id):
            raise ValueError("artifact_id must be non-empty")

        if self.artifact_type not in {
            "observation",
            "principle",
            "strategy",
            "skill",
        }:
            raise ValueError(
                f"invalid artifact_type: {self.artifact_type}"
            )

        if not _clean(self.principle):
            raise ValueError("principle must be non-empty")

        if self.version < 1:
            raise ValueError("version must be >= 1")

        for name in (
            "historical_sample_count",
            "historical_success_count",
            "historical_failure_count",
            "retrieval_count",
            "application_count",
            "success_count",
            "failure_count",
        ):
            value = getattr(self, name)

            if int(value) < 0:
                raise ValueError(
                    f"{name} must be >= 0"
                )

        if (
            self.historical_success_count
            + self.historical_failure_count
            != self.historical_sample_count
        ):
            raise ValueError(
                "historical_success_count + historical_failure_count "
                "must equal historical_sample_count"
            )

        if self.success_count + self.failure_count > self.application_count:
            raise ValueError(
                "success_count + failure_count "
                "cannot exceed application_count"
            )

        object.__setattr__(
            self,
            "confidence",
            _clamp(self.confidence),
        )

        object.__setattr__(
            self,
            "utility",
            _clamp(self.utility),
        )

        object.__setattr__(
            self,
            "conditions",
            _tuple_strings(self.conditions),
        )

        object.__setattr__(
            self,
            "applicability",
            _tuple_strings(self.applicability),
        )

        object.__setattr__(
            self,
            "exclusions",
            _tuple_strings(self.exclusions),
        )

        object.__setattr__(
            self,
            "failure_warnings",
            _tuple_strings(self.failure_warnings),
        )

        object.__setattr__(
            self,
            "source_experience_ids",
            _tuple_strings(self.source_experience_ids),
        )

        object.__setattr__(
            self,
            "evidence_ids",
            _tuple_strings(self.evidence_ids),
        )

        object.__setattr__(
            self,
            "metadata",
            dict(self.metadata or {}),
        )

        if self.supersedes_artifact_id is not None:
            value = _clean(self.supersedes_artifact_id)
            object.__setattr__(
                self,
                "supersedes_artifact_id",
                value or None,
            )

    @property
    def historical_success_rate(self) -> float | None:
        """
        Observed success rate among the historical experiences
        used to derive this artifact.

        This is separate from empirical_success_rate, which measures
        actual post-creation artifact applications.
        """
        if self.historical_sample_count <= 0:
            return None

        return (
            self.historical_success_count
            / self.historical_sample_count
        )

    @property
    def empirical_success_rate(self) -> float | None:
        """
        Observed success rate among successful/failed applications.

        Returns None when no outcome evidence exists.
        """
        observations = (
            self.success_count
            + self.failure_count
        )

        if observations == 0:
            return None

        return self.success_count / observations

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
    ) -> "LearningArtifact":
        """
        Rehydrate a canonical LearningArtifact from its persisted
        dictionary representation.

        This method only reconstructs the canonical object.
        It does not approve, promote, execute, or persist it.
        """
        if not isinstance(data, Mapping):
            raise TypeError(
                "LearningArtifact data must be a mapping"
            )

        required_fields = (
            "artifact_id",
            "artifact_type",
            "principle",
        )

        missing = tuple(
            field_name
            for field_name in required_fields
            if field_name not in data
        )

        if missing:
            raise ValueError(
                "LearningArtifact data is missing required fields: "
                + ", ".join(missing)
            )

        metadata = data.get("metadata") or {}

        if not isinstance(metadata, Mapping):
            raise TypeError(
                "LearningArtifact metadata must be a mapping"
            )

        return cls(
            artifact_id=str(data["artifact_id"]).strip(),
            artifact_type=data["artifact_type"],
            principle=str(data["principle"]).strip(),
            strategy=str(data.get("strategy") or ""),
            task_class=(
                None
                if data.get("task_class") is None
                else str(data.get("task_class")).strip()
            ),
            conditions=tuple(
                str(value)
                for value in (data.get("conditions") or ())
            ),
            applicability=tuple(
                str(value)
                for value in (data.get("applicability") or ())
            ),
            exclusions=tuple(
                str(value)
                for value in (data.get("exclusions") or ())
            ),
            expected_outcome=str(
                data.get("expected_outcome") or ""
            ),
            failure_warnings=tuple(
                str(value)
                for value in (data.get("failure_warnings") or ())
            ),
            source_experience_ids=tuple(
                str(value)
                for value in (data.get("source_experience_ids") or ())
            ),
            evidence_ids=tuple(
                str(value)
                for value in (data.get("evidence_ids") or ())
            ),
            confidence=float(data.get("confidence", 0.0)),
            historical_sample_count=int(
                data.get("historical_sample_count", 0)
            ),
            historical_success_count=int(
                data.get("historical_success_count", 0)
            ),
            historical_failure_count=int(
                data.get("historical_failure_count", 0)
            ),
            retrieval_count=int(
                data.get("retrieval_count", 0)
            ),
            application_count=int(
                data.get("application_count", 0)
            ),
            success_count=int(
                data.get("success_count", 0)
            ),
            failure_count=int(
                data.get("failure_count", 0)
            ),
            utility=float(data.get("utility", 0.0)),
            status=str(data.get("status") or "candidate"),
            version=int(data.get("version", 1)),
            supersedes_artifact_id=(
                None
                if data.get("supersedes_artifact_id") is None
                else str(data.get("supersedes_artifact_id")).strip()
            ),
            created_at=str(data.get("created_at") or _utc_now()),
            last_used_at=(
                None
                if data.get("last_used_at") is None
                else str(data.get("last_used_at")).strip()
            ),
            last_validated_at=(
                None
                if data.get("last_validated_at") is None
                else str(data.get("last_validated_at")).strip()
            ),
            metadata=dict(metadata),
        )

    def with_outcome(
        self,
        status: OutcomeStatus,
    ) -> "LearningArtifact":
        """
        Return a new artifact with deterministic outcome counters updated.

        This does not mutate the existing artifact.
        """

        if status == "success":
            return self._replace(
                application_count=self.application_count + 1,
                success_count=self.success_count + 1,
            )

        if status == "failure":
            return self._replace(
                application_count=self.application_count + 1,
                failure_count=self.failure_count + 1,
            )

        if status in {"partial", "neutral", "unknown"}:
            return self._replace(
                application_count=self.application_count + 1,
            )

        raise ValueError(
            f"unsupported outcome status: {status}"
        )

    def _replace(self, **changes: Any) -> "LearningArtifact":
        values = {
            field_name: getattr(self, field_name)
            for field_name in self.__dataclass_fields__
        }

        values.update(changes)

        return LearningArtifact(**values)


__all__ = [
    "ArtifactType",
    "OutcomeStatus",
    "MemoryOperation",
    "OutcomeRecord",
    "ExperienceRecord",
    "MemoryUseRecord",
    "LearningArtifact",
]
