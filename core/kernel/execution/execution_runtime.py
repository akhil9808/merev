"""
Canonical execution runtime contracts.

IMP-010 establishes the Tier 7 execution boundary responsible
for runtime execution state and lifecycle management.

Runtime behavior is introduced incrementally in later
implementation steps.
"""

import hashlib
import json

from dataclasses import (
    dataclass,
    field,
)

from enum import Enum

from types import MappingProxyType

from typing import (
    Any,
    Mapping,
)


class ExecutionState(str, Enum):
    """
    Canonical lifecycle states for one execution context.
    """

    PENDING = "pending"
    RUNNING = "running"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True)
class ExecutionContext:
    """
    Immutable canonical runtime context for one plan step.
    """

    execution_id: str
    plan_id: str
    step_id: str
    capability_type: str

    inputs: Mapping[str, Any] = field(
        default_factory=dict
    )

    timeout_seconds: float | None = None
    retry_limit: int = 0

    metadata: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:

        for field_name in (
            "execution_id",
            "plan_id",
            "step_id",
            "capability_type",
        ):
            value = getattr(
                self,
                field_name,
            )

            if (
                not isinstance(value, str)
                or not value.strip()
            ):
                raise ValueError(
                    f"{field_name} must not be empty"
                )

        if self.timeout_seconds is not None:
            if (
                not isinstance(
                    self.timeout_seconds,
                    (int, float),
                )
                or isinstance(
                    self.timeout_seconds,
                    bool,
                )
                or self.timeout_seconds <= 0
            ):
                raise ValueError(
                    "timeout_seconds must be greater than 0"
                )

        if (
            not isinstance(
                self.retry_limit,
                int,
            )
            or isinstance(
                self.retry_limit,
                bool,
            )
            or self.retry_limit < 0
        ):
            raise ValueError(
                "retry_limit must be >= 0"
            )

        object.__setattr__(
            self,
            "inputs",
            MappingProxyType(
                dict(self.inputs)
            ),
        )

        object.__setattr__(
            self,
            "metadata",
            MappingProxyType(
                dict(self.metadata)
            ),
        )


@dataclass(frozen=True)
class ExecutionResult:
    """
    Immutable canonical runtime outcome.

    This contract reports execution outcome only. It does not
    evaluate usefulness, quality, reflection, or learning.
    """

    execution_id: str
    state: ExecutionState

    output: Any = None
    error_code: str | None = None
    error_message: str | None = None

    attempts: int = 1
    duration_seconds: float = 0.0

    metadata: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:

        if (
            not isinstance(
                self.execution_id,
                str,
            )
            or not self.execution_id.strip()
        ):
            raise ValueError(
                "execution_id must not be empty"
            )

        if not isinstance(
            self.state,
            ExecutionState,
        ):
            raise TypeError(
                "state must be an ExecutionState"
            )

        if (
            not isinstance(
                self.attempts,
                int,
            )
            or isinstance(
                self.attempts,
                bool,
            )
            or self.attempts < 1
        ):
            raise ValueError(
                "attempts must be >= 1"
            )

        if (
            not isinstance(
                self.duration_seconds,
                (int, float),
            )
            or isinstance(
                self.duration_seconds,
                bool,
            )
            or self.duration_seconds < 0
        ):
            raise ValueError(
                "duration_seconds must be >= 0"
            )

        object.__setattr__(
            self,
            "metadata",
            MappingProxyType(
                dict(self.metadata)
            ),
        )



@dataclass(frozen=True)
class ExecutionIntegrityRecord:
    """
    Immutable SHA-256 integrity record for one execution step.

    This contract contains integrity evidence only. It does not
    persist traces, execute tools, or mutate runtime state.
    """

    execution_id: str
    input_hash: str
    output_hash: str

    def __post_init__(self) -> None:

        if (
            not isinstance(
                self.execution_id,
                str,
            )
            or not self.execution_id.strip()
        ):
            raise ValueError(
                "execution_id must not be empty"
            )

        for field_name in (
            "input_hash",
            "output_hash",
        ):

            value = getattr(
                self,
                field_name,
            )

            if (
                not isinstance(
                    value,
                    str,
                )
                or len(value) != 64
            ):
                raise ValueError(
                    f"{field_name} must be a "
                    "64-character SHA-256 digest"
                )

            try:
                int(
                    value,
                    16,
                )
            except ValueError as exc:
                raise ValueError(
                    f"{field_name} must contain "
                    "hexadecimal characters only"
                ) from exc



@dataclass(frozen=True)
class ExecutionCheckpoint:
    """
    Immutable canonical checkpoint representation for one
    execution context.

    This contract contains only the runtime state required to
    reconstruct an ExecutionContext after interruption.

    Persistence is delegated through an injected checkpoint
    sink. The canonical runtime does not own filesystem-backed
    checkpoint storage.
    """

    execution_id: str
    plan_id: str
    step_id: str
    capability_type: str

    inputs: Mapping[str, Any] = field(
        default_factory=dict
    )

    timeout_seconds: float | None = None
    retry_limit: int = 0
    retry_count: int = 0

    metadata: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:

        for field_name in (
            "execution_id",
            "plan_id",
            "step_id",
            "capability_type",
        ):
            value = getattr(
                self,
                field_name,
            )

            if (
                not isinstance(value, str)
                or not value.strip()
            ):
                raise ValueError(
                    f"{field_name} must not be empty"
                )

        if self.timeout_seconds is not None:
            if (
                not isinstance(
                    self.timeout_seconds,
                    (int, float),
                )
                or isinstance(
                    self.timeout_seconds,
                    bool,
                )
                or self.timeout_seconds <= 0
            ):
                raise ValueError(
                    "timeout_seconds must be greater than 0"
                )

        if (
            not isinstance(
                self.retry_limit,
                int,
            )
            or isinstance(
                self.retry_limit,
                bool,
            )
            or self.retry_limit < 0
        ):
            raise ValueError(
                "retry_limit must be >= 0"
            )

        if (
            not isinstance(
                self.retry_count,
                int,
            )
            or isinstance(
                self.retry_count,
                bool,
            )
            or self.retry_count < 0
        ):
            raise ValueError(
                "retry_count must be >= 0"
            )

        object.__setattr__(
            self,
            "inputs",
            MappingProxyType(
                dict(self.inputs)
            ),
        )

        object.__setattr__(
            self,
            "metadata",
            MappingProxyType(
                dict(self.metadata)
            ),
        )


@dataclass(frozen=True)
class RetryPolicy:
    """
    Immutable canonical retry-policy configuration.

    The policy calculates retry cooldowns only. It does not
    sleep, execute tools, or invoke AgentLoop.
    """

    strategy: str = "exponential"
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    jitter_ratio: float = 0.10

    def __post_init__(self) -> None:

        if self.strategy not in {
            "linear",
            "exponential",
        }:
            raise ValueError(
                "strategy must be 'linear' "
                "or 'exponential'"
            )

        for field_name in (
            "base_delay_seconds",
            "max_delay_seconds",
            "jitter_ratio",
        ):
            value = getattr(
                self,
                field_name,
            )

            if (
                not isinstance(
                    value,
                    (int, float),
                )
                or isinstance(
                    value,
                    bool,
                )
            ):
                raise TypeError(
                    f"{field_name} must be a number"
                )

        if self.base_delay_seconds < 0:
            raise ValueError(
                "base_delay_seconds must be >= 0"
            )

        if self.max_delay_seconds < 0:
            raise ValueError(
                "max_delay_seconds must be >= 0"
            )

        if (
            self.max_delay_seconds
            < self.base_delay_seconds
        ):
            raise ValueError(
                "max_delay_seconds must be >= "
                "base_delay_seconds"
            )

        if not (
            0.0
            <= self.jitter_ratio
            <= 1.0
        ):
            raise ValueError(
                "jitter_ratio must be between "
                "0.0 and 1.0"
            )



@dataclass(frozen=True)
class ExecutionWatchdog:
    """
    Immutable canonical execution deadline record.

    This contract records timeout state only. It does not
    interrupt threads, terminate processes, execute tools,
    sleep, or perform active polling.
    """

    execution_id: str
    started_at: float
    deadline_at: float
    timeout_seconds: float

    def __post_init__(self) -> None:

        if (
            not isinstance(
                self.execution_id,
                str,
            )
            or not self.execution_id.strip()
        ):
            raise ValueError(
                "execution_id must not be empty"
            )

        for field_name in (
            "started_at",
            "deadline_at",
            "timeout_seconds",
        ):
            value = getattr(
                self,
                field_name,
            )

            if (
                not isinstance(
                    value,
                    (int, float),
                )
                or isinstance(
                    value,
                    bool,
                )
            ):
                raise TypeError(
                    f"{field_name} must be a number"
                )

        if self.started_at < 0:
            raise ValueError(
                "started_at must be >= 0"
            )

        if self.timeout_seconds <= 0:
            raise ValueError(
                "timeout_seconds must be > 0"
            )

        if self.deadline_at <= self.started_at:
            raise ValueError(
                "deadline_at must be greater than "
                "started_at"
            )

@dataclass(frozen=True)
class ExecutionResourcePolicy:
    """
    Immutable canonical resource policy for one execution.

    The policy describes execution limits only. It does not
    spawn processes, terminate work, sleep, perform file I/O,
    or depend on an operating-system-specific sandbox.

    Enforcement is delegated to an injected execution boundary
    in later implementation steps.
    """

    timeout_seconds: float | None = None

    max_memory_mb: int | None = None
    max_cpu_seconds: float | None = None

    max_output_bytes: int | None = None

    allow_network: bool = True
    allow_subprocess: bool = True

    def __post_init__(self) -> None:

        self._validate_optional_positive_number(
            "timeout_seconds",
            self.timeout_seconds,
        )

        self._validate_optional_positive_integer(
            "max_memory_mb",
            self.max_memory_mb,
        )

        self._validate_optional_positive_number(
            "max_cpu_seconds",
            self.max_cpu_seconds,
        )

        self._validate_optional_positive_integer(
            "max_output_bytes",
            self.max_output_bytes,
        )

        if not isinstance(
            self.allow_network,
            bool,
        ):
            raise TypeError(
                "allow_network must be a bool"
            )

        if not isinstance(
            self.allow_subprocess,
            bool,
        ):
            raise TypeError(
                "allow_subprocess must be a bool"
            )

    @staticmethod
    def _validate_optional_positive_number(
        field_name: str,
        value,
    ) -> None:

        if value is None:
            return

        if (
            not isinstance(
                value,
                (int, float),
            )
            or isinstance(
                value,
                bool,
            )
            or value <= 0
        ):
            raise ValueError(
                f"{field_name} must be greater than 0"
            )

    @staticmethod
    def _validate_optional_positive_integer(
        field_name: str,
        value,
    ) -> None:

        if value is None:
            return

        if (
            not isinstance(
                value,
                int,
            )
            or isinstance(
                value,
                bool,
            )
            or value <= 0
        ):
            raise ValueError(
                f"{field_name} must be a positive integer"
            )


@dataclass(frozen=True)
class ExecutionEnforcementResult:
    """
    Immutable result returned by an injected resource enforcer.

    The canonical runtime defines and validates this contract only.
    It does not implement operating-system resource enforcement,
    process isolation, sandboxing, or tool execution.
    """

    allowed: bool

    reason: str | None = None

    metadata: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:

        if not isinstance(
            self.allowed,
            bool,
        ):
            raise TypeError(
                "allowed must be a bool"
            )

        if (
            self.reason is not None
            and not isinstance(
                self.reason,
                str,
            )
        ):
            raise TypeError(
                "reason must be a string or None"
            )

        if (
            isinstance(
                self.reason,
                str,
            )
            and not self.reason.strip()
        ):
            raise ValueError(
                "reason must not be empty"
            )

        object.__setattr__(
            self,
            "metadata",
            MappingProxyType(
                dict(self.metadata)
            ),
        )


class ExecutionRuntime:
    """
    Canonical execution runtime state-transition boundary.

    This initial runtime boundary validates execution lifecycle
    transitions only. Execution, persistence, retries, watchdogs,
    checkpoints, and resource ownership are introduced in later
    implementation steps.
    """

    _ALLOWED_TRANSITIONS = {
        ExecutionState.PENDING: frozenset(
            {
                ExecutionState.RUNNING,
                ExecutionState.CANCELLED,
            }
        ),
        ExecutionState.RUNNING: frozenset(
            {
                ExecutionState.RETRYING,
                ExecutionState.COMPLETED,
                ExecutionState.FAILED,
                ExecutionState.CANCELLED,
                ExecutionState.TIMED_OUT,
            }
        ),
        ExecutionState.RETRYING: frozenset(
            {
                ExecutionState.RUNNING,
                ExecutionState.FAILED,
                ExecutionState.CANCELLED,
                ExecutionState.TIMED_OUT,
            }
        ),
        ExecutionState.COMPLETED: frozenset(),
        ExecutionState.FAILED: frozenset(),
        ExecutionState.CANCELLED: frozenset(),
        ExecutionState.TIMED_OUT: frozenset(),
    }

    def __init__(
        self,
        trace_sink=None,
        *,
        retry_policy: RetryPolicy | None = None,
        checkpoint_sink=None,
        resource_policy: ExecutionResourcePolicy | None = None,
        resource_enforcer=None,
    ) -> None:
        """
        Initialize isolated in-memory execution contexts.

        trace_sink is an optional injected observability boundary.
        The canonical runtime does not construct or own legacy
        file-backed observability components.

        retry_policy controls canonical retry-budget and cooldown
        calculations without performing blocking waits.
        """

        if (
            retry_policy is not None
            and not isinstance(
                retry_policy,
                RetryPolicy,
            )
        ):
            raise TypeError(
                "retry_policy must be a "
                "RetryPolicy instance"
            )

        if (
            resource_policy is not None
            and not isinstance(
                resource_policy,
                ExecutionResourcePolicy,
            )
        ):
            raise TypeError(
                "resource_policy must be an "
                "ExecutionResourcePolicy instance"
            )

        self._contexts: dict[
            str,
            ExecutionContext,
        ] = {}

        self._retry_counts: dict[
            str,
            int,
        ] = {}

        self._watchdogs: dict[
            str,
            ExecutionWatchdog,
        ] = {}

        self._trace_sink = trace_sink

        self._checkpoint_sink = checkpoint_sink

        self._retry_policy = (
            retry_policy
            if retry_policy is not None
            else RetryPolicy()
        )


        self._resource_policy = (
            resource_policy
            if resource_policy is not None
            else ExecutionResourcePolicy()
        )


        self._resource_enforcer = (
            resource_enforcer
        )

    @property
    def resource_policy(
        self,
    ) -> ExecutionResourcePolicy:
        """
        Return the immutable default execution resource policy.
        """

        return self._resource_policy

    def resolve_resource_policy(
        self,
        context: ExecutionContext,
        policy: ExecutionResourcePolicy | None = None,
    ) -> ExecutionResourcePolicy:
        """
        Resolve the effective resource policy for one execution.

        An explicitly supplied policy takes precedence over the
        runtime default. If the selected policy has no timeout,
        the immutable ExecutionContext timeout is inherited.

        No execution or resource enforcement occurs here.
        """

        if not isinstance(
            context,
            ExecutionContext,
        ):
            raise TypeError(
                "context must be an ExecutionContext"
            )

        if (
            policy is not None
            and not isinstance(
                policy,
                ExecutionResourcePolicy,
            )
        ):
            raise TypeError(
                "policy must be an "
                "ExecutionResourcePolicy instance"
            )

        selected = (
            policy
            if policy is not None
            else self._resource_policy
        )

        if (
            selected.timeout_seconds is not None
            or context.timeout_seconds is None
        ):
            return selected

        return ExecutionResourcePolicy(
            timeout_seconds=context.timeout_seconds,
            max_memory_mb=selected.max_memory_mb,
            max_cpu_seconds=selected.max_cpu_seconds,
            max_output_bytes=selected.max_output_bytes,
            allow_network=selected.allow_network,
            allow_subprocess=selected.allow_subprocess,
        )

    def enforce_resource_policy(
        self,
        context: ExecutionContext,
        *,
        policy: ExecutionResourcePolicy | None = None,
    ) -> ExecutionEnforcementResult:
        """
        Evaluate one execution against the injected resource boundary.

        If no resource enforcer is configured, execution is allowed.
        The runtime itself performs no operating-system enforcement.
        """

        effective_policy = (
            self.resolve_resource_policy(
                context,
                policy,
            )
        )

        if self._resource_enforcer is None:
            return ExecutionEnforcementResult(
                allowed=True,
                reason=None,
                metadata={
                    "enforcer": "not_configured",
                },
            )

        enforcer = self._resource_enforcer

        if hasattr(
            enforcer,
            "enforce",
        ):
            result = enforcer.enforce(
                context,
                effective_policy,
            )
        elif callable(
            enforcer
        ):
            result = enforcer(
                context,
                effective_policy,
            )
        else:
            raise TypeError(
                "resource_enforcer must be callable "
                "or expose enforce(context, policy)"
            )

        if not isinstance(
            result,
            ExecutionEnforcementResult,
        ):
            raise TypeError(
                "resource_enforcer must return an "
                "ExecutionEnforcementResult"
            )

        return result

    def register_context(
        self,
        context: ExecutionContext,
    ) -> bool:
        """
        Register one isolated active execution context.

        Existing execution IDs cannot be overwritten.
        """

        if not isinstance(
            context,
            ExecutionContext,
        ):
            raise TypeError(
                "context must be an ExecutionContext"
            )

        execution_id = (
            context.execution_id
        )

        if execution_id in self._contexts:
            return False

        self._contexts[
            execution_id
        ] = context

        self._retry_counts[
            execution_id
        ] = 0

        return True

    def get_context(
        self,
        execution_id: str,
    ) -> ExecutionContext | None:
        """
        Return one active execution context.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        return self._contexts.get(
            execution_id
        )

    def has_context(
        self,
        execution_id: str,
    ) -> bool:
        """
        Return whether an execution context is active.
        """

        return (
            self.get_context(
                execution_id
            )
            is not None
        )

    def remove_context(
        self,
        execution_id: str,
    ) -> ExecutionContext | None:
        """
        Remove and return one execution context.

        Removal affects only the requested execution ID.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        context = self._contexts.pop(
            execution_id,
            None,
        )

        self._retry_counts.pop(
            execution_id,
            None,
        )

        self._watchdogs.pop(
            execution_id,
            None,
        )

        return context

    def active_execution_ids(
        self,
    ) -> tuple[str, ...]:
        """
        Return a deterministic snapshot of active IDs.
        """

        return tuple(
            sorted(
                self._contexts.keys()
            )
        )

    def trace_integrity(
        self,
        execution_id: str,
        inputs,
        output,
    ) -> ExecutionIntegrityRecord:
        """
        Compute and commit execution integrity evidence.

        The trace sink is dependency-injected. The canonical
        runtime does not import or construct observability
        persistence implementations directly.
        """

        record = (
            self.compute_integrity_record(
                execution_id=execution_id,
                inputs=inputs,
                output=output,
            )
        )

        if self._trace_sink is None:
            return record

        trace_method = getattr(
            self._trace_sink,
            "trace_event",
            None,
        )

        if not callable(
            trace_method
        ):
            raise TypeError(
                "trace_sink must expose a callable "
                "trace_event method"
            )

        trace_method(
            "execution_integrity",
            payload={
                "execution_id": (
                    record.execution_id
                ),
                "input_hash": (
                    record.input_hash
                ),
                "output_hash": (
                    record.output_hash
                ),
            },
            source="execution_runtime",
        )

        return record

    @staticmethod
    def _canonicalize_for_hash(
        value,
    ) -> bytes:
        """
        Serialize one value deterministically for hashing.
        """

        try:
            serialized = json.dumps(
                value,
                sort_keys=True,
                separators=(
                    ",",
                    ":",
                ),
                ensure_ascii=False,
                default=str,
            )
        except (
            TypeError,
            ValueError,
        ) as exc:
            raise ValueError(
                "value cannot be canonicalized "
                "for integrity hashing"
            ) from exc

        return serialized.encode(
            "utf-8"
        )

    @classmethod
    def compute_sha256(
        cls,
        value,
    ) -> str:
        """
        Compute one deterministic SHA-256 digest.
        """

        canonical_bytes = (
            cls._canonicalize_for_hash(
                value
            )
        )

        return hashlib.sha256(
            canonical_bytes
        ).hexdigest()

    @classmethod
    def compute_integrity_record(
        cls,
        execution_id: str,
        inputs,
        output,
    ) -> ExecutionIntegrityRecord:
        """
        Compute deterministic input and output integrity hashes.

        This method creates immutable integrity evidence only.
        Trace persistence is handled by a separate boundary.
        """

        execution_id = (
            cls._validate_execution_id(
                execution_id
            )
        )

        return ExecutionIntegrityRecord(
            execution_id=execution_id,
            input_hash=cls.compute_sha256(
                inputs
            ),
            output_hash=cls.compute_sha256(
                output
            ),
        )

    def get_retry_count(
        self,
        execution_id: str,
    ) -> int:
        """
        Return the retry count for one active execution.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        if execution_id not in self._contexts:
            raise KeyError(
                f"Unknown execution_id: {execution_id}"
            )

        return self._retry_counts.get(
            execution_id,
            0,
        )

    def can_retry(
        self,
        execution_id: str,
    ) -> bool:
        """
        Return whether retry budget remains.
        """

        context = self.get_context(
            execution_id
        )

        if context is None:
            raise KeyError(
                f"Unknown execution_id: {execution_id}"
            )

        return (
            self.get_retry_count(
                execution_id
            )
            < context.retry_limit
        )

    def register_retry(
        self,
        execution_id: str,
    ) -> int:
        """
        Consume one retry from the execution retry budget.

        Returns the new retry count.
        """

        if not self.can_retry(
            execution_id
        ):
            raise RuntimeError(
                "Retry limit exhausted for "
                f"execution_id: {execution_id}"
            )

        retry_count = (
            self.get_retry_count(
                execution_id
            )
            + 1
        )

        self._retry_counts[
            execution_id
        ] = retry_count

        return retry_count

    def retry_delay_seconds(
        self,
        execution_id: str,
        *,
        jitter_value: float = 0.0,
    ) -> float:
        """
        Calculate cooldown for the current retry count.

        jitter_value is injected for deterministic testing and
        must be between -1.0 and 1.0.

        This method never sleeps.
        """

        if (
            not isinstance(
                jitter_value,
                (int, float),
            )
            or isinstance(
                jitter_value,
                bool,
            )
        ):
            raise TypeError(
                "jitter_value must be a number"
            )

        jitter_value = float(
            jitter_value
        )

        if not (
            -1.0
            <= jitter_value
            <= 1.0
        ):
            raise ValueError(
                "jitter_value must be between "
                "-1.0 and 1.0"
            )

        retry_count = self.get_retry_count(
            execution_id
        )

        if retry_count < 1:
            raise RuntimeError(
                "Retry delay is unavailable before "
                "a retry is registered"
            )

        policy = self._retry_policy

        if policy.strategy == "linear":
            raw_delay = (
                policy.base_delay_seconds
                * retry_count
            )
        else:
            raw_delay = (
                policy.base_delay_seconds
                * (2 ** (retry_count - 1))
            )

        bounded_delay = min(
            raw_delay,
            policy.max_delay_seconds,
        )

        jitter_amount = (
            bounded_delay
            * policy.jitter_ratio
            * jitter_value
        )

        return max(
            0.0,
            bounded_delay + jitter_amount,
        )

    def reset_retry_count(
        self,
        execution_id: str,
    ) -> None:
        """
        Reset retry state for one active execution.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        if execution_id not in self._contexts:
            raise KeyError(
                f"Unknown execution_id: {execution_id}"
            )

        self._retry_counts[
            execution_id
        ] = 0

    def start_watchdog(
        self,
        execution_id: str,
        *,
        started_at: float,
    ) -> ExecutionWatchdog | None:
        """
        Create the deadline record for one active execution.

        Returns None when the execution has no timeout.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        context = self.get_context(
            execution_id
        )

        if context is None:
            raise KeyError(
                f"Unknown execution_id: {execution_id}"
            )

        if context.timeout_seconds is None:
            return None

        if execution_id in self._watchdogs:
            raise ValueError(
                "Watchdog already active for "
                f"execution_id: {execution_id}"
            )

        if (
            not isinstance(
                started_at,
                (int, float),
            )
            or isinstance(
                started_at,
                bool,
            )
        ):
            raise TypeError(
                "started_at must be a number"
            )

        started_at = float(
            started_at
        )

        if started_at < 0:
            raise ValueError(
                "started_at must be >= 0"
            )

        timeout_seconds = float(
            context.timeout_seconds
        )

        watchdog = ExecutionWatchdog(
            execution_id=execution_id,
            started_at=started_at,
            deadline_at=(
                started_at
                + timeout_seconds
            ),
            timeout_seconds=timeout_seconds,
        )

        self._watchdogs[
            execution_id
        ] = watchdog

        return watchdog

    def get_watchdog(
        self,
        execution_id: str,
    ) -> ExecutionWatchdog | None:
        """
        Return the active watchdog for one execution.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        return self._watchdogs.get(
            execution_id
        )

    def has_watchdog(
        self,
        execution_id: str,
    ) -> bool:
        """
        Return whether one execution has an active watchdog.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        return execution_id in self._watchdogs

    def clear_watchdog(
        self,
        execution_id: str,
    ) -> ExecutionWatchdog | None:
        """
        Remove and return one active watchdog.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        return self._watchdogs.pop(
            execution_id,
            None,
        )

    def active_watchdog_ids(
        self,
    ) -> tuple[str, ...]:
        """
        Return active watchdog IDs deterministically.
        """

        return tuple(
            sorted(
                self._watchdogs.keys()
            )
        )

    def is_timed_out(
        self,
        execution_id: str,
        *,
        current_time: float,
    ) -> bool:
        """
        Return whether the execution deadline has expired.

        This operation is deterministic and non-blocking.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        if (
            not isinstance(
                current_time,
                (int, float),
            )
            or isinstance(
                current_time,
                bool,
            )
        ):
            raise TypeError(
                "current_time must be a number"
            )

        current_time = float(
            current_time
        )

        if current_time < 0:
            raise ValueError(
                "current_time must be >= 0"
            )

        watchdog = self._watchdogs.get(
            execution_id
        )

        if watchdog is None:
            return False

        return (
            current_time
            >= watchdog.deadline_at
        )

    def create_checkpoint(
        self,
        execution_id: str,
    ) -> ExecutionCheckpoint:
        """
        Create an immutable checkpoint from one active execution
        context.

        Creating the checkpoint is deterministic and does not
        itself require a persistence sink.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        context = self.get_context(
            execution_id
        )

        if context is None:
            raise KeyError(
                "Unknown execution context: "
                f"{execution_id}"
            )

        return ExecutionCheckpoint(
            execution_id=context.execution_id,
            plan_id=context.plan_id,
            step_id=context.step_id,
            capability_type=(
                context.capability_type
            ),
            inputs=context.inputs,
            timeout_seconds=(
                context.timeout_seconds
            ),
            retry_limit=context.retry_limit,
            retry_count=self.get_retry_count(
                execution_id
            ),
            metadata=context.metadata,
        )

    def save_checkpoint(
        self,
        execution_id: str,
    ) -> ExecutionCheckpoint:
        """
        Create and persist one canonical execution checkpoint
        through the injected checkpoint sink.

        Supported sink boundary:

            save_checkpoint(checkpoint)

        No filesystem-backed checkpoint implementation is
        constructed or imported by the canonical runtime.
        """

        checkpoint = self.create_checkpoint(
            execution_id
        )

        if self._checkpoint_sink is None:
            return checkpoint

        save_method = getattr(
            self._checkpoint_sink,
            "save_checkpoint",
            None,
        )

        if not callable(save_method):
            raise TypeError(
                "checkpoint_sink must provide a callable "
                "save_checkpoint(checkpoint) method"
            )

        save_method(
            checkpoint
        )

        return checkpoint

    def load_checkpoint(
        self,
        execution_id: str,
    ) -> ExecutionCheckpoint | None:
        """
        Load one canonical execution checkpoint through the
        injected checkpoint sink.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        if self._checkpoint_sink is None:
            return None

        load_method = getattr(
            self._checkpoint_sink,
            "load_checkpoint",
            None,
        )

        if not callable(load_method):
            raise TypeError(
                "checkpoint_sink must provide a callable "
                "load_checkpoint(execution_id) method"
            )

        checkpoint = load_method(
            execution_id
        )

        if checkpoint is None:
            return None

        if not isinstance(
            checkpoint,
            ExecutionCheckpoint,
        ):
            raise TypeError(
                "checkpoint sink must return an "
                "ExecutionCheckpoint or None"
            )

        if (
            checkpoint.execution_id
            != execution_id
        ):
            raise ValueError(
                "Loaded checkpoint execution_id does "
                "not match requested execution_id"
            )

        return checkpoint

    def restore_context(
        self,
        checkpoint: ExecutionCheckpoint,
    ) -> ExecutionContext:
        """
        Reconstruct and register one execution context using
        checkpoint data only.

        Existing active execution IDs cannot be overwritten.
        Retry state is restored from the checkpoint.
        """

        if not isinstance(
            checkpoint,
            ExecutionCheckpoint,
        ):
            raise TypeError(
                "checkpoint must be an "
                "ExecutionCheckpoint"
            )

        execution_id = (
            checkpoint.execution_id
        )

        if self.has_context(
            execution_id
        ):
            raise ValueError(
                "Execution context already active: "
                f"{execution_id}"
            )

        context = ExecutionContext(
            execution_id=(
                checkpoint.execution_id
            ),
            plan_id=checkpoint.plan_id,
            step_id=checkpoint.step_id,
            capability_type=(
                checkpoint.capability_type
            ),
            inputs=checkpoint.inputs,
            timeout_seconds=(
                checkpoint.timeout_seconds
            ),
            retry_limit=(
                checkpoint.retry_limit
            ),
            metadata=checkpoint.metadata,
        )

        registered = self.register_context(
            context
        )

        if not registered:
            raise RuntimeError(
                "Failed to restore execution context"
            )

        self._retry_counts[
            execution_id
        ] = checkpoint.retry_count

        return context

    def resume_from_checkpoint(
        self,
        execution_id: str,
    ) -> ExecutionContext | None:
        """
        Load and restore one execution context exclusively from
        canonical checkpoint data.
        """

        checkpoint = self.load_checkpoint(
            execution_id
        )

        if checkpoint is None:
            return None

        return self.restore_context(
            checkpoint
        )

    def purge_checkpoint(
        self,
        execution_id: str,
    ) -> bool:
        """
        Purge persisted checkpoint state through the injected
        checkpoint sink.

        Supported sink boundary:

            purge_checkpoint(execution_id)

        If no sink is configured, the operation safely reports
        False.
        """

        execution_id = (
            self._validate_execution_id(
                execution_id
            )
        )

        if self._checkpoint_sink is None:
            return False

        purge_method = getattr(
            self._checkpoint_sink,
            "purge_checkpoint",
            None,
        )

        if not callable(purge_method):
            raise TypeError(
                "checkpoint_sink must provide a callable "
                "purge_checkpoint(execution_id) method"
            )

        result = purge_method(
            execution_id
        )

        if result is None:
            return True

        return bool(result)

    @staticmethod
    def _validate_execution_id(
        execution_id: str,
    ) -> str:
        """
        Validate one execution identifier.
        """

        if (
            not isinstance(
                execution_id,
                str,
            )
            or not execution_id.strip()
        ):
            raise ValueError(
                "execution_id must not be empty"
            )

        return execution_id

    @classmethod
    def can_transition(
        cls,
        current_state: ExecutionState,
        target_state: ExecutionState,
    ) -> bool:
        """
        Return whether one execution-state transition is legal.
        """

        if not isinstance(
            current_state,
            ExecutionState,
        ):
            raise TypeError(
                "current_state must be an "
                "ExecutionState instance"
            )

        if not isinstance(
            target_state,
            ExecutionState,
        ):
            raise TypeError(
                "target_state must be an "
                "ExecutionState instance"
            )

        return target_state in (
            cls._ALLOWED_TRANSITIONS[
                current_state
            ]
        )

    @classmethod
    def transition(
        cls,
        current_state: ExecutionState,
        target_state: ExecutionState,
    ) -> ExecutionState:
        """
        Validate and return one execution-state transition.

        The operation is deterministic and side-effect free.
        """

        if not cls.can_transition(
            current_state,
            target_state,
        ):
            raise ValueError(
                "Invalid execution state transition: "
                f"{current_state.value} -> "
                f"{target_state.value}"
            )

        return target_state
