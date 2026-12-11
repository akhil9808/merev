from __future__ import annotations

from typing import Any, Mapping

from core.learning.learning_artifacts import (
    ExperienceRecord,
    OutcomeRecord,
    _utc_now,
)
from core.reflection.reflection_engine import (
    ReflectionRecord,
)


class ReflectionToExperienceAdapter:
    """
    Deterministic boundary between ReflectionEngine and the
    canonical experience-learning model.

    Responsibilities:
        ReflectionRecord -> ExperienceRecord

    Non-responsibilities:
        - learning
        - strategy extraction
        - memory persistence
        - promotion
        - utility updates
        - LLM calls
        - execution
        - mutation of ReflectionRecord
    """

    ADAPTER_VERSION = "1.0"

    def __init__(self) -> None:
        self._timestamp_cache: dict[str, str] = {}

    def to_experience(
        self,
        reflection: ReflectionRecord,
        *,
        task_id: str,
        goal: str,
        context: Mapping[str, Any] | None = None,
        state: Mapping[str, Any] | None = None,
        actions: tuple[str, ...] | list[str] = (),
        retrieved_memory_ids: tuple[str, ...] | list[str] = (),
        selected_artifact_ids: tuple[str, ...] | list[str] = (),
        environment_fingerprint: str | None = None,
    ) -> ExperienceRecord:
        """
        Convert one canonical ReflectionRecord into one
        canonical ExperienceRecord.

        task_id and goal are explicitly required because the
        current ReflectionRecord does not contain them.

        The adapter does not infer missing task identity.
        """

        if not isinstance(
            reflection,
            ReflectionRecord,
        ):
            raise TypeError(
                "reflection must be a ReflectionRecord"
            )

        normalized_task_id = str(
            task_id or ""
        ).strip()

        if not normalized_task_id:
            raise ValueError(
                "task_id must be non-empty"
            )

        normalized_goal = str(
            goal or ""
        ).strip()

        if not normalized_goal:
            raise ValueError(
                "goal must be non-empty"
            )

        trace_id = getattr(reflection, "trace_id", None)
        if not hasattr(self, "_timestamp_cache"):
            self._timestamp_cache = {}
        if trace_id and trace_id in self._timestamp_cache:
            created_at = self._timestamp_cache[trace_id]
        else:
            created_at = _utc_now()
            if trace_id:
                self._timestamp_cache[trace_id] = created_at

        outcome = self._build_outcome(
            reflection,
            created_at=created_at,
        )

        tools = ()

        if reflection.tool_id:
            tools = (
                str(
                    reflection.tool_id
                ).strip(),
            )

        normalized_actions = self._normalize_strings(
            actions
        )

        normalized_context = dict(
            context or {}
        )

        normalized_state = dict(
            state or {}
        )

        if reflection.capability_type:
            normalized_context[
                "capability_type"
            ] = reflection.capability_type

        normalized_context[
            "reflection_adapter_version"
        ] = self.ADAPTER_VERSION

        normalized_context[
            "reflection_confidence_verified"
        ] = reflection.confidence_verified

        if reflection.failure_analysis:
            normalized_context[
                "failure_pipeline_stage"
            ] = (
                reflection
                .failure_analysis
                .pipeline_stage
            )

            normalized_context[
                "failure_recoverable"
            ] = (
                reflection
                .failure_analysis
                .recoverable
            )

        return ExperienceRecord(
            experience_id=(
                f"experience:{reflection.trace_id}"
            ),
            created_at=created_at,
            task_id=normalized_task_id,
            goal=normalized_goal,
            context=normalized_context,
            state=normalized_state,
            actions=normalized_actions,
            tools=tools,
            retrieved_memory_ids=(
                self._normalize_strings(
                    retrieved_memory_ids
                )
            ),
            selected_artifact_ids=(
                self._normalize_strings(
                    selected_artifact_ids
                )
            ),
            outcome=outcome,
            observations=(
                self._normalize_strings(
                    reflection.observations
                )
            ),
            execution_trace_ids=(
                reflection.trace_id,
            ),
            environment_fingerprint=(
                environment_fingerprint
            ),
        )

    @staticmethod
    def _build_outcome(
        reflection: ReflectionRecord,
        *,
        created_at: str | None = None,
    ) -> OutcomeRecord:
        """
        Translate reflection quality/failure signals into
        the canonical OutcomeRecord.

        No subjective interpretation is introduced.
        """

        if reflection.goal_satisfied:
            status = "success"
        elif reflection.failure_analysis is not None:
            status = "failure"
        else:
            status = "partial"

        failure_reason = None

        if reflection.failure_analysis:
            failure_reason = (
                reflection
                .failure_analysis
                .root_cause
            )

        evidence_ids = (
            f"reflection:{reflection.trace_id}",
        )

        kwargs = {"created_at": created_at} if created_at else {}
        return OutcomeRecord(
            outcome_id=(
                f"outcome:{reflection.trace_id}"
            ),
            **kwargs,
            status=status,
            goal_satisfied=(
                reflection.goal_satisfied
            ),
            summary=(
                "Execution reflection outcome"
            ),
            failure_reason=failure_reason,
            evidence_ids=evidence_ids,
            quality_score=(
                reflection
                .quality_score
                .overall_score
            ),
            confidence_score=(
                reflection
                .quality_score
                .confidence_score
            ),
        )

    @staticmethod
    def _normalize_strings(
        values: Any,
    ) -> tuple[str, ...]:
        if values is None:
            return ()

        if isinstance(
            values,
            str,
        ):
            value = values.strip()

            return (
                (value,)
                if value
                else ()
            )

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
            value = str(
                values
            ).strip()

            return (
                (value,)
                if value
                else ()
            )


__all__ = [
    "ReflectionToExperienceAdapter",
]
