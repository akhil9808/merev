"""
Canonical capability registration and discovery contracts.

The CapabilityRegistry is the authoritative catalog for
abstract capabilities and their tool/provider bindings.

This module performs registration, validation, and discovery
only. It does not execute tools, invoke providers, perform
planning, or classify user intent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from typing import Any

from providers import ProviderRegistration


@dataclass(
    frozen=True,
    slots=True,
)
class CapabilitySchema:
    """
    Immutable definition of an abstract capability contract.
    """

    capability_type: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    metadata: dict[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:

        if not isinstance(
            self.capability_type,
            str,
        ):
            raise TypeError(
                "CapabilitySchema.capability_type "
                "must be a string"
            )

        if not self.capability_type.strip():
            raise ValueError(
                "CapabilitySchema.capability_type "
                "must not be empty"
            )

        if not isinstance(
            self.input_schema,
            dict,
        ):
            raise TypeError(
                "CapabilitySchema.input_schema "
                "must be a dictionary"
            )

        if not isinstance(
            self.output_schema,
            dict,
        ):
            raise TypeError(
                "CapabilitySchema.output_schema "
                "must be a dictionary"
            )

        if not isinstance(
            self.metadata,
            dict,
        ):
            raise TypeError(
                "CapabilitySchema.metadata "
                "must be a dictionary"
            )


@dataclass(
    frozen=True,
    slots=True,
)
class CapabilityResolution:
    """
    Immutable result of canonical capability resolution.

    Records the requested capability and selected binding
    without executing the selected tool or provider.
    """

    capability_type: str
    selected: "CandidateBinding | None"

    @property
    def resolved(self) -> bool:
        return self.selected is not None


@dataclass(
    frozen=True,
    slots=True,
)
class CandidateBinding:
    """
    Immutable candidate binding returned by discovery.

    Selection of the final candidate belongs to the
    downstream discovery layer.
    """

    capability_type: str
    tool_id: str
    provider_id: str
    health_status: str = "unknown"
    reliability: float = 0.0
    cost_coefficient: float = 1.0


_HEALTH_RANK = {
    "healthy": 0,
    "unknown": 1,
    "degraded": 2,
    "unhealthy": 3,
}


class CapabilityRegistry:
    """
    Thread-safe canonical capability registry.

    Public behavior is intentionally limited to capability
    registration, tool registration, candidate discovery,
    and tool input-schema validation.
    """

    def __init__(self) -> None:

        self._lock = RLock()

        self._capabilities: dict[
            str,
            CapabilitySchema,
        ] = {}

        self._bindings: dict[
            str,
            list[CandidateBinding],
        ] = {}

        self._tool_capabilities: dict[
            str,
            str,
        ] = {}

        # IMP-011 Step 4:
        # Canonical provider registration metadata.
        # The capability registry stores declarative provider
        # contracts only. It does not instantiate or invoke
        # concrete provider implementations.
        self._providers: dict[
            str,
            ProviderRegistration,
        ] = {}

        self._discovery_cache: dict[
            str,
            tuple[CandidateBinding, ...],
        ] = {}

    def register_capability(
        self,
        schema: CapabilitySchema,
    ) -> bool:
        """
        Register one canonical capability schema.
        """

        if not isinstance(
            schema,
            CapabilitySchema,
        ):
            raise TypeError(
                "schema must be a "
                "CapabilitySchema instance"
            )

        capability_type = (
            schema.capability_type.strip()
        )

        with self._lock:

            if capability_type in (
                self._capabilities
            ):
                return False

            self._capabilities[
                capability_type
            ] = schema

            self._bindings.setdefault(
                capability_type,
                [],
            )

            self._invalidate_cache()

        return True


    def register_provider(
        self,
        registration: ProviderRegistration,
    ) -> bool:
        """
        Register canonical provider metadata.

        Provider registration is declarative only. The registry
        stores provider identity and capability metadata without
        importing, constructing, selecting, or invoking concrete
        provider implementations.
        """

        if not isinstance(
            registration,
            ProviderRegistration,
        ):
            raise TypeError(
                "registration must be a "
                "ProviderRegistration instance"
            )

        provider_id = self._require_identifier(
            registration.provider_id,
            "provider_id",
        )

        with self._lock:

            if provider_id in self._providers:
                return False

            self._providers[
                provider_id
            ] = registration

            self._invalidate_cache()

        return True

    def get_provider_registration(
        self,
        provider_id: str,
    ) -> ProviderRegistration | None:
        """
        Return canonical registration metadata for one provider.

        The returned contract contains declarative provider
        metadata only and does not expose a provider runtime.
        """

        provider_id = self._require_identifier(
            provider_id,
            "provider_id",
        )

        with self._lock:

            return self._providers.get(
                provider_id
            )

    def has_provider(
        self,
        provider_id: str,
    ) -> bool:
        """
        Return whether provider metadata is registered.
        """

        provider_id = self._require_identifier(
            provider_id,
            "provider_id",
        )

        with self._lock:

            return (
                provider_id
                in self._providers
            )

    def list_provider_registrations(
        self,
    ) -> tuple[ProviderRegistration, ...]:
        """
        Return an immutable snapshot of registered provider metadata.

        The snapshot is sorted by provider ID to provide deterministic
        discovery input independent of registration order.

        Provider registration remains declarative. This method does
        not construct, select, health-check, or invoke providers.
        """

        with self._lock:

            return tuple(
                self._providers[
                    provider_id
                ]
                for provider_id in sorted(
                    self._providers
                )
            )

    def register_tool(
        self,
        tool_id: str,
        capability_type: str,
        provider_id: str,
        *,
        health_status: str = "unknown",
        reliability: float = 0.0,
        cost_coefficient: float = 1.0,
    ) -> bool:
        """
        Register a tool/provider binding for a capability.

        Detailed schema compatibility validation is added in
        the next implementation step.
        """

        tool_id = self._require_identifier(
            tool_id,
            "tool_id",
        )

        capability_type = (
            self._require_identifier(
                capability_type,
                "capability_type",
            )
        )

        provider_id = self._require_identifier(
            provider_id,
            "provider_id",
        )

        health_status = self._require_identifier(
            health_status,
            "health_status",
        )

        if not isinstance(
            reliability,
            (int, float),
        ) or isinstance(
            reliability,
            bool,
        ):
            raise TypeError(
                "reliability must be a number"
            )

        reliability = float(
            reliability
        )

        if not (
            0.0
            <= reliability
            <= 1.0
        ):
            raise ValueError(
                "reliability must be between "
                "0.0 and 1.0"
            )

        if not isinstance(
            cost_coefficient,
            (int, float),
        ) or isinstance(
            cost_coefficient,
            bool,
        ):
            raise TypeError(
                "cost_coefficient must be a number"
            )

        cost_coefficient = float(
            cost_coefficient
        )

        if cost_coefficient < 0.0:
            raise ValueError(
                "cost_coefficient must not "
                "be negative"
            )

        with self._lock:

            if capability_type not in (
                self._capabilities
            ):
                return False

            existing_capability = (
                self._tool_capabilities.get(
                    tool_id
                )
            )

            if existing_capability is not None:
                return False

            binding = CandidateBinding(
                capability_type=(
                    capability_type
                ),
                tool_id=tool_id,
                provider_id=provider_id,
                health_status=(
                    health_status
                ),
                reliability=(
                    reliability
                ),
                cost_coefficient=(
                    cost_coefficient
                ),
            )

            self._bindings[
                capability_type
            ].append(
                binding
            )

            self._tool_capabilities[
                tool_id
            ] = capability_type

            self._invalidate_cache()

        return True

    def update_tool_reliability(
        self,
        tool_id: str,
        reliability: float,
    ) -> bool:
        """
        Update the longitudinal reliability of a registered tool.

        Reliability is canonical registry state used for candidate
        ranking. The registry accepts the already-calculated value;
        learning policy remains owned by LearningEngine.
        """

        tool_id = self._require_identifier(
            tool_id,
            "tool_id",
        )

        if not isinstance(
            reliability,
            (int, float),
        ) or isinstance(
            reliability,
            bool,
        ):
            raise TypeError(
                "reliability must be a number"
            )

        reliability = float(
            reliability
        )

        if not (
            0.0
            <= reliability
            <= 1.0
        ):
            raise ValueError(
                "reliability must be between "
                "0.0 and 1.0"
            )

        with self._lock:

            capability_type = (
                self._tool_capabilities.get(
                    tool_id
                )
            )

            if capability_type is None:
                return False

            bindings = self._bindings.get(
                capability_type,
                [],
            )

            updated = False
            new_bindings = []

            for binding in bindings:

                if binding.tool_id == tool_id:

                    binding = CandidateBinding(
                        capability_type=(
                            binding.capability_type
                        ),
                        tool_id=binding.tool_id,
                        provider_id=(
                            binding.provider_id
                        ),
                        health_status=(
                            binding.health_status
                        ),
                        reliability=reliability,
                        cost_coefficient=(
                            binding.cost_coefficient
                        ),
                    )

                    updated = True

                new_bindings.append(
                    binding
                )

            if not updated:
                return False

            self._bindings[
                capability_type
            ] = new_bindings

            self._invalidate_cache()

        return True

    def update_tool_health(
        self,
        tool_id: str,
        health_status: str,
    ) -> bool:
        """
        Update the runtime health status of a registered tool.

        Health state affects candidate discovery ordering but
        does not remove the tool from the canonical registry.
        """

        tool_id = self._require_identifier(
            tool_id,
            "tool_id",
        )

        if not isinstance(
            health_status,
            str,
        ):
            raise TypeError(
                "health_status must be a string"
            )

        health_status = (
            health_status
            .strip()
            .lower()
        )

        if health_status not in _HEALTH_RANK:
            raise ValueError(
                "Unsupported health_status: "
                f"{health_status!r}"
            )

        with self._lock:

            capability_type = (
                self._tool_capabilities.get(
                    tool_id
                )
            )

            if capability_type is None:
                return False

            bindings = self._bindings.get(
                capability_type,
                [],
            )

            updated = False
            new_bindings = []

            for binding in bindings:

                if binding.tool_id == tool_id:

                    binding = CandidateBinding(
                        capability_type=(
                            binding.capability_type
                        ),
                        tool_id=binding.tool_id,
                        provider_id=(
                            binding.provider_id
                        ),
                        health_status=(
                            health_status
                        ),
                        reliability=(
                            binding.reliability
                        ),
                        cost_coefficient=(
                            binding.cost_coefficient
                        ),
                    )

                    updated = True

                new_bindings.append(
                    binding
                )

            if not updated:
                return False

            self._bindings[
                capability_type
            ] = new_bindings

            self._invalidate_cache()

        return True

    def resolve(
        self,
        capability_type: str,
    ) -> CapabilityResolution:
        """
        Resolve a capability into an immutable canonical result.

        This method records selection state only. It does not
        execute tools, providers, workers, or external services.
        """

        capability_type = (
            self._require_identifier(
                capability_type,
                "capability_type",
            )
        )

        selected = self.resolve_capability(
            capability_type
        )

        return CapabilityResolution(
            capability_type=capability_type,
            selected=selected,
        )

    def resolve_capability(
        self,
        capability_type: str,
    ) -> CandidateBinding | None:
        """
        Resolve the highest-ranked candidate for a capability.

        Resolution uses canonical candidate discovery ordering
        and remains execution-agnostic. The registry selects a
        binding but does not invoke the underlying tool or
        provider.
        """

        capability_type = (
            self._require_identifier(
                capability_type,
                "capability_type",
            )
        )

        candidates = self.discover_candidates(
            capability_type
        )

        if not candidates:
            return None

        return candidates[0]

    def discover_candidates(
        self,
        capability_type: str,
    ) -> list[CandidateBinding]:
        """
        Return deterministic candidate bindings for an
        abstract capability.
        """

        capability_type = (
            self._require_identifier(
                capability_type,
                "capability_type",
            )
        )

        with self._lock:

            cached = (
                self._discovery_cache.get(
                    capability_type
                )
            )

            if cached is not None:
                return list(
                    cached
                )

            candidates = tuple(
                sorted(
                    self._bindings.get(
                        capability_type,
                        [],
                    ),
                    key=lambda candidate: (
                        _HEALTH_RANK.get(
                            candidate.health_status,
                            _HEALTH_RANK[
                                "unknown"
                            ],
                        ),
                        -candidate.reliability,
                        candidate.cost_coefficient,
                        candidate.tool_id,
                        candidate.provider_id,
                    ),
                )
            )

            self._discovery_cache[
                capability_type
            ] = candidates

            return list(
                candidates
            )

    def validate_tool_schema(
        self,
        tool_id: str,
        input_data: dict,
    ) -> bool:
        """
        Validate tool input data against its capability.

        Full JSON-schema type validation is added in the next
        implementation step.
        """

        tool_id = self._require_identifier(
            tool_id,
            "tool_id",
        )

        if not isinstance(
            input_data,
            dict,
        ):
            return False

        with self._lock:

            capability_type = (
                self._tool_capabilities.get(
                    tool_id
                )
            )

            if capability_type is None:
                return False

            schema = self._capabilities.get(
                capability_type
            )

            if schema is None:
                return False

            return self._validate_value(
                input_data,
                schema.input_schema,
            )

    @classmethod
    def _validate_value(
        cls,
        value: Any,
        schema: dict[str, Any],
    ) -> bool:
        """
        Validate a value against the canonical schema subset.

        Supported schema keywords:
        - type
        - required
        - properties
        - items
        - additionalProperties

        Validation is intentionally dependency-free and
        deterministic.
        """

        if not isinstance(
            schema,
            dict,
        ):
            return False

        expected_type = schema.get(
            "type"
        )

        if expected_type is not None:

            type_checks = {
                "object": lambda item: isinstance(
                    item,
                    dict,
                ),
                "array": lambda item: isinstance(
                    item,
                    list,
                ),
                "string": lambda item: isinstance(
                    item,
                    str,
                ),
                "integer": lambda item: (
                    isinstance(
                        item,
                        int,
                    )
                    and not isinstance(
                        item,
                        bool,
                    )
                ),
                "number": lambda item: (
                    isinstance(
                        item,
                        (int, float),
                    )
                    and not isinstance(
                        item,
                        bool,
                    )
                ),
                "boolean": lambda item: isinstance(
                    item,
                    bool,
                ),
                "null": lambda item: (
                    item is None
                ),
            }

            validator = type_checks.get(
                expected_type
            )

            if validator is None:
                return False

            if not validator(
                value
            ):
                return False

        if expected_type == "object":

            required = schema.get(
                "required",
                [],
            )

            if not isinstance(
                required,
                list,
            ):
                return False

            if not all(
                isinstance(
                    field_name,
                    str,
                )
                for field_name in required
            ):
                return False

            for field_name in required:

                if field_name not in value:
                    return False

            properties = schema.get(
                "properties",
                {},
            )

            if not isinstance(
                properties,
                dict,
            ):
                return False

            for (
                field_name,
                field_schema,
            ) in properties.items():

                if field_name not in value:
                    continue

                if not cls._validate_value(
                    value[field_name],
                    field_schema,
                ):
                    return False

            if (
                schema.get(
                    "additionalProperties",
                    True,
                )
                is False
            ):

                unknown_fields = (
                    set(value)
                    - set(properties)
                )

                if unknown_fields:
                    return False

        if expected_type == "array":

            item_schema = schema.get(
                "items"
            )

            if item_schema is not None:

                if not isinstance(
                    item_schema,
                    dict,
                ):
                    return False

                for item in value:

                    if not cls._validate_value(
                        item,
                        item_schema,
                    ):
                        return False

        return True

    def _invalidate_cache(
        self,
    ) -> None:

        self._discovery_cache.clear()

    @staticmethod
    def _require_identifier(
        value: str,
        field_name: str,
    ) -> str:

        if not isinstance(
            value,
            str,
        ):
            raise TypeError(
                f"{field_name} must be a string"
            )

        value = value.strip()

        if not value:
            raise ValueError(
                f"{field_name} must not be empty"
            )

        return value
