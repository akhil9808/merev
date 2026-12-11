"""
Canonical provider discovery and selection contracts.

IMP-011 Step 5A establishes deterministic provider scoring and
selection without provider execution, health probing, or runtime
binding.

The Discovery engine operates exclusively on declarative metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import TYPE_CHECKING, Mapping, Sequence

from providers import ProviderRegistration


if TYPE_CHECKING:
    from core.capabilities.registry import CapabilityRegistry


@dataclass(
    frozen=True,
    slots=True,
)
class ProviderSelectionMetrics:
    """
    Runtime-neutral provider selection metrics.

    cost:
        Relative provider cost. Lower values are preferred.

    success_rate:
        Historical success ratio in the inclusive range [0.0, 1.0].

    latency_ms:
        Observed or estimated latency in milliseconds.
        Lower values are preferred.
    """

    cost: float = 0.0
    success_rate: float = 1.0
    latency_ms: float = 0.0

    def __post_init__(
        self,
    ) -> None:

        cost = float(
            self.cost
        )

        success_rate = float(
            self.success_rate
        )

        latency_ms = float(
            self.latency_ms
        )

        if (
            not isfinite(cost)
            or cost < 0.0
        ):
            raise ValueError(
                "cost must be a finite "
                "non-negative number"
            )

        if (
            not isfinite(success_rate)
            or not 0.0 <= success_rate <= 1.0
        ):
            raise ValueError(
                "success_rate must be a finite "
                "number between 0.0 and 1.0"
            )

        if (
            not isfinite(latency_ms)
            or latency_ms < 0.0
        ):
            raise ValueError(
                "latency_ms must be a finite "
                "non-negative number"
            )

        object.__setattr__(
            self,
            "cost",
            cost,
        )

        object.__setattr__(
            self,
            "success_rate",
            success_rate,
        )

        object.__setattr__(
            self,
            "latency_ms",
            latency_ms,
        )


@dataclass(
    frozen=True,
    slots=True,
)
class ProviderSelectionCandidate:
    """
    One immutable provider candidate and its selection evidence.
    """

    registration: ProviderRegistration
    metrics: ProviderSelectionMetrics
    score: float


class ProviderDiscovery:
    """
    Deterministic provider discovery and scoring boundary.

    This component does not instantiate providers, invoke providers,
    perform health checks, or own execution lifecycle state.
    """

    def __init__(
        self,
        *,
        cost_weight: float = 1.0,
        success_weight: float = 1.0,
        latency_weight: float = 1.0,
    ) -> None:

        self._cost_weight = (
            self._validate_weight(
                cost_weight,
                "cost_weight",
            )
        )

        self._success_weight = (
            self._validate_weight(
                success_weight,
                "success_weight",
            )
        )

        self._latency_weight = (
            self._validate_weight(
                latency_weight,
                "latency_weight",
            )
        )

    @staticmethod
    def _validate_weight(
        value: float,
        name: str,
    ) -> float:

        value = float(
            value
        )

        if (
            not isfinite(value)
            or value < 0.0
        ):
            raise ValueError(
                f"{name} must be a finite "
                "non-negative number"
            )

        return value

    @property
    def weights(
        self,
    ) -> Mapping[str, float]:
        """
        Return immutable scoring-weight metadata.
        """

        return MappingProxyType(
            {
                "cost": self._cost_weight,
                "success_rate": self._success_weight,
                "latency_ms": self._latency_weight,
            }
        )

    def score(
        self,
        metrics: ProviderSelectionMetrics,
    ) -> float:
        """
        Compute one deterministic provider score.

        Higher scores are preferred.

        Success contributes positively.
        Cost and latency contribute negatively through bounded
        inverse normalization, avoiding assumptions about units.
        """

        if not isinstance(
            metrics,
            ProviderSelectionMetrics,
        ):
            raise TypeError(
                "metrics must be a "
                "ProviderSelectionMetrics instance"
            )

        cost_score = (
            1.0
            / (
                1.0
                + metrics.cost
            )
        )

        latency_score = (
            1.0
            / (
                1.0
                + metrics.latency_ms
            )
        )

        weighted_total = (
            (
                cost_score
                * self._cost_weight
            )
            + (
                metrics.success_rate
                * self._success_weight
            )
            + (
                latency_score
                * self._latency_weight
            )
        )

        total_weight = (
            self._cost_weight
            + self._success_weight
            + self._latency_weight
        )

        if total_weight == 0.0:
            return 0.0

        return (
            weighted_total
            / total_weight
        )

    def rank(
        self,
        registrations: Sequence[
            ProviderRegistration
        ],
        metrics_by_provider: Mapping[
            str,
            ProviderSelectionMetrics,
        ],
    ) -> tuple[
        ProviderSelectionCandidate,
        ...,
    ]:
        """
        Rank registered providers using supplied selection metadata.

        Providers without metrics are excluded rather than assigned
        invented runtime evidence.
        """

        candidates = []

        for registration in registrations:

            if not isinstance(
                registration,
                ProviderRegistration,
            ):
                raise TypeError(
                    "registrations must contain only "
                    "ProviderRegistration instances"
                )

            metrics = metrics_by_provider.get(
                registration.provider_id
            )

            if metrics is None:
                continue

            if not isinstance(
                metrics,
                ProviderSelectionMetrics,
            ):
                raise TypeError(
                    "metrics_by_provider values must be "
                    "ProviderSelectionMetrics instances"
                )

            candidates.append(
                ProviderSelectionCandidate(
                    registration=registration,
                    metrics=metrics,
                    score=self.score(
                        metrics
                    ),
                )
            )

        return tuple(
            sorted(
                candidates,
                key=lambda candidate: (
                    -candidate.score,
                    candidate.registration.provider_id,
                ),
            )
        )

    @staticmethod
    def _registry_registrations(
        registry: "CapabilityRegistry",
    ) -> tuple[ProviderRegistration, ...]:
        """
        Read one deterministic provider-registration snapshot.

        Discovery consumes declarative registry metadata only and
        does not take ownership of provider registration.
        """

        snapshot_method = getattr(
            registry,
            "list_provider_registrations",
            None,
        )

        if (
            snapshot_method is None
            or not callable(
                snapshot_method
            )
        ):
            raise TypeError(
                "registry must expose callable "
                "list_provider_registrations()"
            )

        registrations = snapshot_method()

        if not isinstance(
            registrations,
            tuple,
        ):
            raise TypeError(
                "list_provider_registrations() "
                "must return a tuple"
            )

        for registration in registrations:

            if not isinstance(
                registration,
                ProviderRegistration,
            ):
                raise TypeError(
                    "registry provider snapshot must "
                    "contain only ProviderRegistration "
                    "instances"
                )

        return registrations

    def rank_registered(
        self,
        registry: "CapabilityRegistry",
        metrics_by_provider: Mapping[
            str,
            ProviderSelectionMetrics,
        ],
    ) -> tuple[
        ProviderSelectionCandidate,
        ...,
    ]:
        """
        Rank providers from the registry's current metadata snapshot.

        Selection metrics remain external runtime evidence and are
        not invented or persisted by the Capability Registry.
        """

        return self.rank(
            self._registry_registrations(
                registry
            ),
            metrics_by_provider,
        )

    @staticmethod
    def _capability_provider_registrations(
        registry: "CapabilityRegistry",
        capability_type: str,
    ) -> tuple[ProviderRegistration, ...]:
        """
        Return registered providers eligible for one capability.

        Eligibility is derived from the Capability Registry's
        canonical candidate bindings. Provider registration remains
        the source of provider metadata, while capability bindings
        remain the source of capability eligibility.

        Multiple tool bindings for the same provider are collapsed
        into one provider registration.
        """

        if not isinstance(
            capability_type,
            str,
        ):
            raise TypeError(
                "capability_type must be a string"
            )

        capability_type = (
            capability_type.strip()
        )

        if not capability_type:
            raise ValueError(
                "capability_type must not be empty"
            )

        discover_method = getattr(
            registry,
            "discover_candidates",
            None,
        )

        if (
            discover_method is None
            or not callable(
                discover_method
            )
        ):
            raise TypeError(
                "registry must expose callable "
                "discover_candidates()"
            )

        bindings = discover_method(
            capability_type
        )

        try:
            binding_snapshot = tuple(
                bindings
            )
        except TypeError as exc:
            raise TypeError(
                "discover_candidates() must return "
                "an iterable of candidate bindings"
            ) from exc

        provider_ids: set[str] = set()

        for binding in binding_snapshot:

            provider_id = getattr(
                binding,
                "provider_id",
                None,
            )

            if not isinstance(
                provider_id,
                str,
            ):
                raise TypeError(
                    "capability candidate bindings "
                    "must expose string provider_id"
                )

            provider_id = (
                provider_id.strip()
            )

            if not provider_id:
                raise ValueError(
                    "capability candidate provider_id "
                    "must not be empty"
                )

            health_status = getattr(
                binding,
                "health_status",
                "unknown",
            )

            if not isinstance(
                health_status,
                str,
            ):
                raise TypeError(
                    "capability candidate bindings "
                    "must expose string health_status"
                )

            health_status = (
                health_status
                .strip()
                .lower()
            )

            if health_status == "unhealthy":
                continue

            provider_ids.add(
                provider_id
            )

        registrations = (
            ProviderDiscovery
            ._registry_registrations(
                registry
            )
        )

        return tuple(
            registration
            for registration in registrations
            if registration.provider_id
            in provider_ids
        )

    def rank_capability(
        self,
        registry: "CapabilityRegistry",
        capability_type: str,
        metrics_by_provider: Mapping[
            str,
            ProviderSelectionMetrics,
        ],
    ) -> tuple[
        ProviderSelectionCandidate,
        ...,
    ]:
        """
        Rank registered providers eligible for one capability.

        Capability eligibility comes from canonical registry
        bindings. Provider scoring continues to use explicit
        external runtime evidence.
        """

        registrations = (
            self._capability_provider_registrations(
                registry,
                capability_type,
            )
        )

        return self.rank(
            registrations,
            metrics_by_provider,
        )

    def select_capability(
        self,
        registry: "CapabilityRegistry",
        capability_type: str,
        metrics_by_provider: Mapping[
            str,
            ProviderSelectionMetrics,
        ],
    ) -> ProviderSelectionCandidate | None:
        """
        Select the highest-ranked registered provider eligible
        for one abstract capability.
        """

        ranked = self.rank_capability(
            registry,
            capability_type,
            metrics_by_provider,
        )

        if not ranked:
            return None

        return ranked[0]

    def select_registered(
        self,
        registry: "CapabilityRegistry",
        metrics_by_provider: Mapping[
            str,
            ProviderSelectionMetrics,
        ],
    ) -> ProviderSelectionCandidate | None:
        """
        Select from the registry's current provider snapshot.

        The registry is queried at call time, preserving late binding.
        """

        ranked = self.rank_registered(
            registry,
            metrics_by_provider,
        )

        if not ranked:
            return None

        return ranked[0]

    def select(
        self,
        registrations: Sequence[
            ProviderRegistration
        ],
        metrics_by_provider: Mapping[
            str,
            ProviderSelectionMetrics,
        ],
    ) -> ProviderSelectionCandidate | None:
        """
        Select the highest-ranked provider candidate.

        Selection is performed at call time, preserving the
        late-binding boundary required by IMP-011.
        """

        ranked = self.rank(
            registrations,
            metrics_by_provider,
        )

        if not ranked:
            return None

        return ranked[0]
