"""
Canonical provider abstraction contracts.

IMP-011 Step 2 establishes the provider-neutral Tier 2 boundary.

This module contains contracts only. It must not contain concrete
provider implementations, provider selection logic, orchestration,
tool execution, memory access, or capability registration logic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping


def _immutable_mapping(
    value: Mapping[str, Any] | None,
) -> Mapping[str, Any]:
    """
    Return an immutable shallow copy of a mapping.

    Canonical contract objects must not retain direct references to
    caller-owned mutable dictionaries.
    """

    if value is None:
        return MappingProxyType({})

    if not isinstance(value, Mapping):
        raise TypeError(
            "Expected a mapping."
        )

    return MappingProxyType(
        dict(value)
    )


@dataclass(frozen=True)
class ProviderConfig:
    """
    Provider-neutral configuration contract.

    Concrete providers may interpret settings according to their own
    implementation requirements while remaining behind BaseProvider.
    """

    provider_id: str
    settings: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(
        self,
    ) -> None:

        if not isinstance(
            self.provider_id,
            str,
        ):
            raise TypeError(
                "provider_id must be a string."
            )

        if not self.provider_id.strip():
            raise ValueError(
                "provider_id must not be empty."
            )

        object.__setattr__(
            self,
            "settings",
            _immutable_mapping(
                self.settings
            ),
        )


@dataclass(frozen=True)
class CallPayload:
    """
    Provider-neutral request payload.

    The operation identifies the requested provider capability.
    Parameters contain provider-neutral call data.
    """

    operation: str
    parameters: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(
        self,
    ) -> None:

        if not isinstance(
            self.operation,
            str,
        ):
            raise TypeError(
                "operation must be a string."
            )

        if not self.operation.strip():
            raise ValueError(
                "operation must not be empty."
            )

        object.__setattr__(
            self,
            "parameters",
            _immutable_mapping(
                self.parameters
            ),
        )


class ProviderErrorCode(str, Enum):
    """
    ARCH-004 canonical execution error codes that may originate
    from the provider abstraction boundary.

    Values match the repository-wide canonical execution error
    taxonomy exactly.

    Provider-specific failure details belong in diagnostic
    metadata and must not create a competing error taxonomy.
    """

    PROVIDER_ERROR = "ProviderError"
    NETWORK_ERROR = "NetworkError"
    TIMEOUT_ERROR = "TimeoutError"


@dataclass(frozen=True)
class ProviderError:
    """
    Canonical normalized provider failure.

    raw_exception_type is diagnostic metadata only. The original
    exception object must not cross the provider abstraction boundary.
    """

    code: ProviderErrorCode
    diagnostic: str
    raw_exception_type: str | None = None

    def __post_init__(
        self,
    ) -> None:

        if not isinstance(
            self.code,
            ProviderErrorCode,
        ):
            raise TypeError(
                "code must be a ProviderErrorCode."
            )

        if not isinstance(
            self.diagnostic,
            str,
        ):
            raise TypeError(
                "diagnostic must be a string."
            )

        diagnostic = self.diagnostic.strip()

        if not diagnostic:
            raise ValueError(
                "diagnostic must not be empty."
            )

        if (
            self.raw_exception_type is not None
            and not isinstance(
                self.raw_exception_type,
                str,
            )
        ):
            raise TypeError(
                "raw_exception_type must be a string "
                "or None."
            )

        raw_exception_type = (
            self.raw_exception_type.strip()
            if self.raw_exception_type is not None
            else None
        )

        if raw_exception_type == "":
            raw_exception_type = None

        object.__setattr__(
            self,
            "diagnostic",
            diagnostic,
        )

        object.__setattr__(
            self,
            "raw_exception_type",
            raw_exception_type,
        )


def normalize_provider_exception(
    exception: BaseException,
    *,
    code: ProviderErrorCode = ProviderErrorCode.PROVIDER_ERROR,
    diagnostic: str | None = None,
) -> ProviderError:
    """
    Normalize one caught provider exception.

    This function deliberately does not guess provider-specific
    exception classes. Concrete provider adapters own taxonomy
    mapping because only they understand their client library.

    The default ProviderError code provides the canonical ARCH-004
    boundary for otherwise unmapped provider exceptions.
    """

    if not isinstance(
        exception,
        BaseException,
    ):
        raise TypeError(
            "exception must be a BaseException."
        )

    if not isinstance(
        code,
        ProviderErrorCode,
    ):
        raise TypeError(
            "code must be a ProviderErrorCode."
        )

    if (
        diagnostic is not None
        and not isinstance(
            diagnostic,
            str,
        )
    ):
        raise TypeError(
            "diagnostic must be a string or None."
        )

    resolved_diagnostic = (
        diagnostic.strip()
        if diagnostic is not None
        else str(exception).strip()
    )

    if not resolved_diagnostic:
        resolved_diagnostic = (
            exception.__class__.__name__
        )

    return ProviderError(
        code=code,
        diagnostic=resolved_diagnostic,
        raw_exception_type=(
            exception.__class__.__name__
        ),
    )


def provider_error_response(
    error: ProviderError,
) -> "ProviderResponse":
    """
    Convert a normalized ProviderError into the canonical failed
    ProviderResponse contract.
    """

    if not isinstance(
        error,
        ProviderError,
    ):
        raise TypeError(
            "error must be a ProviderError."
        )

    return ProviderResponse(
        success=False,
        error_code=error.code.value,
        diagnostic=error.diagnostic,
    )


@dataclass(frozen=True)
class ProviderResponse:
    """
    Canonical provider response contract.

    Provider-specific exceptions and response formats must be normalized
    into this contract before crossing the provider abstraction boundary.
    """

    success: bool
    data: Any = None
    error_code: str | None = None
    diagnostic: str | None = None

    def __post_init__(
        self,
    ) -> None:

        if not isinstance(
            self.success,
            bool,
        ):
            raise TypeError(
                "success must be a boolean."
            )

        if (
            not self.success
            and not self.error_code
        ):
            raise ValueError(
                "Failed provider responses require an error_code."
            )

        if (
            self.error_code is not None
            and not isinstance(
                self.error_code,
                str,
            )
        ):
            raise TypeError(
                "error_code must be a string or None."
            )

        if (
            self.diagnostic is not None
            and not isinstance(
                self.diagnostic,
                str,
            )
        ):
            raise TypeError(
                "diagnostic must be a string or None."
            )

        if self.error_code is not None:

            normalized_error_code = (
                self.error_code.strip()
            )

            if not normalized_error_code:
                raise ValueError(
                    "error_code must not be empty."
                )

            object.__setattr__(
                self,
                "error_code",
                normalized_error_code,
            )

        if self.diagnostic is not None:

            normalized_diagnostic = (
                self.diagnostic.strip()
            )

            if not normalized_diagnostic:
                raise ValueError(
                    "diagnostic must not be empty."
                )

            object.__setattr__(
                self,
                "diagnostic",
                normalized_diagnostic,
            )


@dataclass(frozen=True)
class LivenessReport:
    """
    Provider-neutral liveness result.

    latency_ms records the observed liveness-check duration when known.
    """

    provider_id: str
    alive: bool
    latency_ms: float | None = None
    diagnostic: str | None = None

    def __post_init__(
        self,
    ) -> None:

        if not isinstance(
            self.provider_id,
            str,
        ):
            raise TypeError(
                "provider_id must be a string."
            )

        if not self.provider_id.strip():
            raise ValueError(
                "provider_id must not be empty."
            )

        if not isinstance(
            self.alive,
            bool,
        ):
            raise TypeError(
                "alive must be a boolean."
            )

        if (
            self.latency_ms is not None
            and self.latency_ms < 0
        ):
            raise ValueError(
                "latency_ms must not be negative."
            )


@dataclass(frozen=True)
class ProviderRegistration:
    """
    Canonical provider registration metadata.

    This immutable contract declares the metadata that a provider
    supplies to the Capability Registry during system bootstrap.

    Compatibility verification, capability mapping, provider selection,
    routing, and execution remain outside the provider abstraction layer.
    """

    provider_id: str
    supported_models: tuple[str, ...] = ()
    latency_bounds_ms: Mapping[str, Any] = field(
        default_factory=dict
    )
    parameter_schemas: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(
        self,
    ) -> None:

        if not isinstance(
            self.provider_id,
            str,
        ):
            raise TypeError(
                "provider_id must be a string."
            )

        provider_id = (
            self.provider_id.strip()
        )

        if not provider_id:
            raise ValueError(
                "provider_id must not be empty."
            )

        if not isinstance(
            self.supported_models,
            tuple,
        ):
            raise TypeError(
                "supported_models must be a tuple."
            )

        normalized_models = []

        for model in self.supported_models:

            if not isinstance(
                model,
                str,
            ):
                raise TypeError(
                    "supported_models entries "
                    "must be strings."
                )

            normalized_model = (
                model.strip()
            )

            if not normalized_model:
                raise ValueError(
                    "supported_models entries "
                    "must not be empty."
                )

            normalized_models.append(
                normalized_model
            )

        if (
            len(normalized_models)
            != len(set(normalized_models))
        ):
            raise ValueError(
                "supported_models must not "
                "contain duplicates."
            )

        object.__setattr__(
            self,
            "provider_id",
            provider_id,
        )

        object.__setattr__(
            self,
            "supported_models",
            tuple(normalized_models),
        )

        object.__setattr__(
            self,
            "latency_bounds_ms",
            _immutable_mapping(
                self.latency_bounds_ms
            ),
        )

        object.__setattr__(
            self,
            "parameter_schemas",
            _immutable_mapping(
                self.parameter_schemas
            ),
        )


class BaseProvider(ABC):
    """
    Canonical provider abstraction.

    All concrete provider implementations must inherit from this
    interface and implement exactly these provider operations:

        configure
        execute_call
        check_liveness
    """

    @abstractmethod
    def configure(
        self,
        config: ProviderConfig,
    ) -> bool:
        """
        Configure the provider.

        Returns True when configuration is accepted successfully.
        """

        raise NotImplementedError

    @abstractmethod
    def execute_call(
        self,
        payload: CallPayload,
    ) -> ProviderResponse:
        """
        Execute one provider call through the canonical boundary.
        """

        raise NotImplementedError

    @abstractmethod
    def check_liveness(
        self,
    ) -> LivenessReport:
        """
        Perform a rapid provider liveness check.

        Concrete implementations must enforce the IMP-011 maximum
        liveness timeout of two seconds.
        """

        raise NotImplementedError


__all__ = [
    "BaseProvider",
    "ProviderErrorCode",
    "ProviderError",
    "normalize_provider_exception",
    "provider_error_response",
    "ProviderRegistration",
    "ProviderConfig",
    "CallPayload",
    "ProviderResponse",
    "LivenessReport",
]
