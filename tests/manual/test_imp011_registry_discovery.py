import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.capabilities.registry import (
    CapabilityRegistry,
    CapabilitySchema,
)

from core.kernel.discovery import (
    ProviderDiscovery,
    ProviderSelectionCandidate,
    ProviderSelectionMetrics,
)

from providers import ProviderRegistration


CAPABILITY = "LLMChat"


def make_registration(
    provider_id,
    models=(),
):
    return ProviderRegistration(
        provider_id=provider_id,
        supported_models=tuple(models),
        latency_bounds_ms={
            "min": 0,
            "max": 2000,
        },
        parameter_schemas={
            "chat": {
                "type": "object",
            }
        },
    )


def make_registry():
    registry = CapabilityRegistry()

    registered = registry.register_capability(
        CapabilitySchema(
            capability_type=CAPABILITY,
            input_schema={
                "type": "object",
            },
            output_schema={
                "type": "object",
            },
        )
    )

    assert registered is True

    return registry


def test_provider_registration_round_trip():
    registry = make_registry()

    registration = make_registration(
        "provider-b",
        ("model-b",),
    )

    assert (
        registry.register_provider(
            registration
        )
        is True
    )

    assert (
        registry.register_provider(
            registration
        )
        is False
    )

    assert registry.has_provider(
        "provider-b"
    )

    assert (
        registry.get_provider_registration(
            "provider-b"
        )
        == registration
    )


def test_provider_registration_snapshot_is_deterministic():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-z"
        )
    )

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    snapshot = (
        registry.list_provider_registrations()
    )

    assert isinstance(
        snapshot,
        tuple,
    )

    assert [
        registration.provider_id
        for registration in snapshot
    ] == [
        "provider-a",
        "provider-z",
    ]


def test_provider_registration_snapshot_is_immutable():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    snapshot = (
        registry.list_provider_registrations()
    )

    assert isinstance(
        snapshot,
        tuple,
    )

    try:
        snapshot.append(
            make_registration(
                "provider-b"
            )
        )
    except AttributeError:
        pass
    else:
        raise AssertionError(
            "Provider registration snapshot "
            "must be immutable."
        )


def test_selection_metrics_validation():
    valid = ProviderSelectionMetrics(
        cost=0.1,
        success_rate=1.0,
        latency_ms=10.0,
    )

    assert valid.cost == 0.1
    assert valid.success_rate == 1.0
    assert valid.latency_ms == 10.0

    invalid_values = [
        {
            "cost": -1.0,
            "success_rate": 1.0,
            "latency_ms": 1.0,
        },
        {
            "cost": 0.0,
            "success_rate": -0.1,
            "latency_ms": 1.0,
        },
        {
            "cost": 0.0,
            "success_rate": 1.1,
            "latency_ms": 1.0,
        },
        {
            "cost": 0.0,
            "success_rate": 1.0,
            "latency_ms": -1.0,
        },
    ]

    for values in invalid_values:
        try:
            ProviderSelectionMetrics(
                **values
            )
        except ValueError:
            pass
        else:
            raise AssertionError(
                "Invalid selection metrics "
                f"were accepted: {values!r}"
            )


def test_selection_metrics_are_immutable():
    metrics = ProviderSelectionMetrics(
        cost=0.1,
        success_rate=1.0,
        latency_ms=10.0,
    )

    try:
        metrics.cost = 9.0
    except (
        FrozenInstanceError,
        AttributeError,
    ):
        pass
    else:
        raise AssertionError(
            "ProviderSelectionMetrics "
            "must be immutable."
        )


def test_deterministic_scoring_order():
    discovery = ProviderDiscovery()

    healthy_fast = discovery.score(
        ProviderSelectionMetrics(
            cost=0.1,
            success_rate=1.0,
            latency_ms=10.0,
        )
    )

    healthy_slow = discovery.score(
        ProviderSelectionMetrics(
            cost=0.1,
            success_rate=1.0,
            latency_ms=1000.0,
        )
    )

    cheap_unreliable = discovery.score(
        ProviderSelectionMetrics(
            cost=0.0,
            success_rate=0.1,
            latency_ms=10.0,
        )
    )

    assert (
        healthy_fast
        > healthy_slow
        > cheap_unreliable
    )


def test_rank_excludes_provider_without_metrics():
    discovery = ProviderDiscovery()

    registrations = (
        make_registration(
            "provider-a"
        ),
        make_registration(
            "provider-b"
        ),
    )

    ranked = discovery.rank(
        registrations,
        {
            "provider-a":
                ProviderSelectionMetrics(
                    cost=0.1,
                    success_rate=1.0,
                    latency_ms=10.0,
                )
        },
    )

    assert len(ranked) == 1

    assert (
        ranked[0]
        .registration
        .provider_id
        == "provider-a"
    )


def test_rank_registered_uses_registry_snapshot():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-b"
        )
    )

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    discovery = ProviderDiscovery()

    metrics = {
        "provider-a":
            ProviderSelectionMetrics(
                cost=0.1,
                success_rate=1.0,
                latency_ms=10.0,
            ),
        "provider-b":
            ProviderSelectionMetrics(
                cost=1.0,
                success_rate=0.5,
                latency_ms=500.0,
            ),
    }

    ranked = discovery.rank_registered(
        registry,
        metrics,
    )

    assert len(ranked) == 2

    assert all(
        isinstance(
            candidate,
            ProviderSelectionCandidate,
        )
        for candidate in ranked
    )

    assert (
        ranked[0]
        .registration
        .provider_id
        == "provider-a"
    )


def test_select_registered_is_late_bound():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    discovery = ProviderDiscovery()

    metrics = {
        "provider-a":
            ProviderSelectionMetrics(
                cost=1.0,
                success_rate=0.5,
                latency_ms=500.0,
            ),
        "provider-b":
            ProviderSelectionMetrics(
                cost=0.0,
                success_rate=1.0,
                latency_ms=1.0,
            ),
    }

    first = discovery.select_registered(
        registry,
        metrics,
    )

    assert first is not None

    assert (
        first.registration.provider_id
        == "provider-a"
    )

    registry.register_provider(
        make_registration(
            "provider-b"
        )
    )

    second = discovery.select_registered(
        registry,
        metrics,
    )

    assert second is not None

    assert (
        second.registration.provider_id
        == "provider-b"
    )


def test_capability_scoped_selection():
    registry = make_registry()

    provider_a = make_registration(
        "provider-a"
    )

    provider_b = make_registration(
        "provider-b"
    )

    registry.register_provider(
        provider_a
    )

    registry.register_provider(
        provider_b
    )

    assert registry.register_tool(
        "tool-a",
        CAPABILITY,
        "provider-a",
        health_status="healthy",
        reliability=1.0,
        cost_coefficient=1.0,
    )

    discovery = ProviderDiscovery()

    metrics = {
        "provider-a":
            ProviderSelectionMetrics(
                cost=1.0,
                success_rate=0.8,
                latency_ms=100.0,
            ),
        "provider-b":
            ProviderSelectionMetrics(
                cost=0.0,
                success_rate=1.0,
                latency_ms=1.0,
            ),
    }

    selected = discovery.select_capability(
        registry,
        CAPABILITY,
        metrics,
    )

    assert selected is not None

    assert (
        selected.registration.provider_id
        == "provider-a"
    )


def test_capability_selection_deduplicates_provider():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    assert registry.register_tool(
        "tool-a-1",
        CAPABILITY,
        "provider-a",
    )

    assert registry.register_tool(
        "tool-a-2",
        CAPABILITY,
        "provider-a",
    )

    discovery = ProviderDiscovery()

    ranked = discovery.rank_capability(
        registry,
        CAPABILITY,
        {
            "provider-a":
                ProviderSelectionMetrics(
                    cost=0.1,
                    success_rate=1.0,
                    latency_ms=10.0,
                )
        },
    )

    assert len(ranked) == 1

    assert (
        ranked[0]
        .registration
        .provider_id
        == "provider-a"
    )


def test_unbound_provider_is_not_capability_eligible():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    discovery = ProviderDiscovery()

    selected = discovery.select_capability(
        registry,
        CAPABILITY,
        {
            "provider-a":
                ProviderSelectionMetrics(
                    cost=0.0,
                    success_rate=1.0,
                    latency_ms=1.0,
                )
        },
    )

    assert selected is None


def test_unhealthy_primary_provider_falls_back():
    registry = make_registry()

    provider_a = make_registration(
        "provider-a"
    )

    provider_b = make_registration(
        "provider-b"
    )

    registry.register_provider(
        provider_a
    )

    registry.register_provider(
        provider_b
    )

    assert registry.register_tool(
        "tool-a",
        CAPABILITY,
        "provider-a",
        health_status="unhealthy",
    )

    assert registry.register_tool(
        "tool-b",
        CAPABILITY,
        "provider-b",
        health_status="healthy",
    )

    discovery = ProviderDiscovery()

    metrics = {
        "provider-a":
            ProviderSelectionMetrics(
                cost=0.0,
                success_rate=1.0,
                latency_ms=1.0,
            ),
        "provider-b":
            ProviderSelectionMetrics(
                cost=1.0,
                success_rate=0.5,
                latency_ms=500.0,
            ),
    }

    selected = discovery.select_capability(
        registry,
        CAPABILITY,
        metrics,
    )

    assert selected is not None

    assert (
        selected.registration.provider_id
        == "provider-b"
    )


def test_unknown_health_provider_remains_eligible():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    assert registry.register_tool(
        "tool-a",
        CAPABILITY,
        "provider-a",
    )

    discovery = ProviderDiscovery()

    selected = discovery.select_capability(
        registry,
        CAPABILITY,
        {
            "provider-a":
                ProviderSelectionMetrics(
                    cost=0.1,
                    success_rate=1.0,
                    latency_ms=10.0,
                )
        },
    )

    assert selected is not None

    assert (
        selected.registration.provider_id
        == "provider-a"
    )


def test_provider_with_mixed_binding_health_remains_eligible():
    registry = make_registry()

    registry.register_provider(
        make_registration(
            "provider-a"
        )
    )

    assert registry.register_tool(
        "tool-a-unhealthy",
        CAPABILITY,
        "provider-a",
        health_status="unhealthy",
    )

    assert registry.register_tool(
        "tool-a-healthy",
        CAPABILITY,
        "provider-a",
        health_status="healthy",
    )

    discovery = ProviderDiscovery()

    ranked = discovery.rank_capability(
        registry,
        CAPABILITY,
        {
            "provider-a":
                ProviderSelectionMetrics(
                    cost=0.1,
                    success_rate=1.0,
                    latency_ms=10.0,
                )
        },
    )

    assert len(ranked) == 1

    assert (
        ranked[0].registration.provider_id
        == "provider-a"
    )



def test_selection_candidate_is_immutable():
    candidate = ProviderSelectionCandidate(
        registration=make_registration(
            "provider-a"
        ),
        metrics=ProviderSelectionMetrics(),
        score=1.0,
    )

    try:
        candidate.score = 0.0
    except (
        FrozenInstanceError,
        AttributeError,
    ):
        pass
    else:
        raise AssertionError(
            "ProviderSelectionCandidate "
            "must be immutable."
        )


def run_tests():
    tests = [
        test_provider_registration_round_trip,
        test_provider_registration_snapshot_is_deterministic,
        test_provider_registration_snapshot_is_immutable,
        test_selection_metrics_validation,
        test_selection_metrics_are_immutable,
        test_deterministic_scoring_order,
        test_rank_excludes_provider_without_metrics,
        test_rank_registered_uses_registry_snapshot,
        test_select_registered_is_late_bound,
        test_capability_scoped_selection,
        test_capability_selection_deduplicates_provider,
        test_unbound_provider_is_not_capability_eligible,
        test_unhealthy_primary_provider_falls_back,
        test_unknown_health_provider_remains_eligible,
        test_provider_with_mixed_binding_health_remains_eligible,
        test_selection_candidate_is_immutable,
    ]

    failures = []

    for test in tests:
        try:
            test()

            print(
                "PASS:",
                test.__name__,
            )

        except Exception as exc:
            failures.append(
                (
                    test.__name__,
                    exc,
                )
            )

            print(
                "FAIL:",
                test.__name__,
                "->",
                repr(exc),
            )

    print()

    print(
        "IMP-011 registry/discovery "
        f"tests passed: "
        f"{len(tests) - len(failures)}"
        f"/{len(tests)}"
    )

    if failures:
        print()

        for name, exc in failures:
            print(
                "FAILED:",
                name,
                "->",
                repr(exc),
            )

        raise SystemExit(1)


if __name__ == "__main__":
    run_tests()
