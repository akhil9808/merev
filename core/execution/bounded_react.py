"""
Nexora FIX-09 — bounded ReAct-style execution policy.

This module does not plan tasks and does not select tools.
It only coordinates bounded action/observation/retry behavior
around an already-authorized step executor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping


@dataclass(frozen=True)
class ReActObservation:
    attempt: int
    success: bool
    retryable: bool
    output: Any
    execution_state: Any = None
    execution_id: Any = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ReActResult:
    success: bool
    attempts: int
    output: Any
    observations: tuple[ReActObservation, ...] = ()


class BoundedReActController:
    """
    Bounded action/observation/adjustment controller.

    executor:
        Callable receiving an observation-aware context dict and returning
        a mapping describing the execution result.

    retry_decider:
        Callable receiving the normalized observation and returning True
        when another bounded attempt is appropriate.
    """

    def __init__(self, max_attempts: int = 2):
        if not isinstance(max_attempts, int):
            raise TypeError("max_attempts must be int.")

        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1.")

        self.max_attempts = max_attempts

    def run(
        self,
        executor: Callable[[dict[str, Any]], Any],
        retry_decider: Callable[[ReActObservation], bool],
        initial_context: Mapping[str, Any] | None = None,
    ) -> ReActResult:

        if not callable(executor):
            raise TypeError("executor must be callable.")

        if not callable(retry_decider):
            raise TypeError("retry_decider must be callable.")

        context = dict(initial_context or {})
        observations: list[ReActObservation] = []

        for attempt in range(1, self.max_attempts + 1):

            context["react_attempt"] = attempt

            raw = executor(dict(context))

            observation = self._normalize_observation(
                attempt=attempt,
                raw=raw,
            )

            observations.append(observation)

            if observation.success:
                return ReActResult(
                    success=True,
                    attempts=attempt,
                    output=observation.output,
                    observations=tuple(observations),
                )

            if attempt >= self.max_attempts:
                break

            if not observation.retryable:
                break

            should_retry = bool(
                retry_decider(observation)
            )

            if not should_retry:
                break

            # Only carry forward the bounded observation from the same step.
            # No global memory lookup is performed here.
            context["previous_observation"] = {
                "attempt": observation.attempt,
                "success": observation.success,
                "retryable": observation.retryable,
                "output": observation.output,
                "execution_state": observation.execution_state,
                "execution_id": observation.execution_id,
                "metadata": dict(observation.metadata),
            }

        final = observations[-1]

        return ReActResult(
            success=False,
            attempts=len(observations),
            output=final.output,
            observations=tuple(observations),
        )

    @staticmethod
    def _normalize_observation(
        attempt: int,
        raw: Any,
    ) -> ReActObservation:

        if isinstance(raw, ReActObservation):
            return raw

        if isinstance(raw, Mapping):
            metadata = raw.get("metadata")
            if not isinstance(metadata, Mapping):
                metadata = {}

            state = raw.get(
                "execution_state",
                raw.get("state"),
            )

            execution_id = raw.get(
                "execution_id"
            )

            success = bool(
                raw.get("success", False)
            )

            retryable = bool(
                raw.get("retryable", False)
            )

            return ReActObservation(
                attempt=attempt,
                success=success,
                retryable=retryable,
                output=raw.get(
                    "output",
                    raw.get("result"),
                ),
                execution_state=state,
                execution_id=execution_id,
                metadata=dict(metadata),
            )

        return ReActObservation(
            attempt=attempt,
            success=False,
            retryable=False,
            output=raw,
            metadata={
                "normalization": "non_mapping_result",
            },
        )
