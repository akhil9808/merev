"""
IMP-007 canonical CapabilityRegistry regression tests.

Validates:
- canonical capability registration
- canonical schema validation
- deterministic candidate ranking
- health-aware candidate ranking
- capability resolution boundary
- canonical immutable resolution contract
- unresolved capability behavior
- legacy resolution compatibility
- execution-agnostic resolution
"""

from dataclasses import FrozenInstanceError

from core.capabilities.registry import (
    CapabilityRegistry,
    CapabilityResolution,
    CapabilitySchema,
    CandidateBinding,
)


def build_registry():
    registry = CapabilityRegistry()

    schema = CapabilitySchema(
        capability_type="web_search",
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                },
            },
            "required": [
                "query",
            ],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
        },
    )

    assert registry.register_capability(
        schema
    )

    return registry


def test_capability_registration():
    registry = build_registry()

    # Duplicate registration confirms that the
    # capability already exists in the registry.
    schema = CapabilitySchema(
        capability_type="web_search",
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                },
            },
            "required": [
                "query",
            ],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
        },
    )

    assert (
        registry.register_capability(
            schema
        )
        is False
    )


def test_schema_validation():
    registry = build_registry()

    assert registry.register_tool(
        "tool_schema_test",
        "web_search",
        "provider_schema_test",
    )

    valid_input = {
        "query": "latest AI news",
    }

    assert registry.validate_tool_schema(
        "tool_schema_test",
        valid_input,
    )

    assert not registry.validate_tool_schema(
        "tool_schema_test",
        {},
    )


def test_deterministic_candidate_ranking():
    registry = build_registry()

    assert registry.register_tool(
        "tool_expensive",
        "web_search",
        "provider_b",
        reliability=0.95,
        cost_coefficient=2.0,
    )

    assert registry.register_tool(
        "tool_best",
        "web_search",
        "provider_a",
        reliability=0.95,
        cost_coefficient=1.0,
    )

    assert registry.register_tool(
        "tool_lower",
        "web_search",
        "provider_c",
        reliability=0.80,
        cost_coefficient=0.1,
    )

    candidates = (
        registry.discover_candidates(
            "web_search"
        )
    )

    assert [
        candidate.tool_id
        for candidate in candidates
    ] == [
        "tool_best",
        "tool_expensive",
        "tool_lower",
    ]


def test_health_aware_ranking():
    registry = build_registry()

    assert registry.register_tool(
        "tool_unknown",
        "web_search",
        "provider_unknown",
        reliability=0.99,
        cost_coefficient=0.1,
    )

    assert registry.register_tool(
        "tool_healthy",
        "web_search",
        "provider_healthy",
        reliability=0.95,
        cost_coefficient=1.0,
    )

    assert registry.update_tool_health(
        "tool_healthy",
        "healthy",
    )

    candidates = (
        registry.discover_candidates(
            "web_search"
        )
    )

    assert (
        candidates[0].tool_id
        == "tool_healthy"
    )


def test_capability_resolution():
    registry = build_registry()

    assert registry.register_tool(
        "tool_unknown",
        "web_search",
        "provider_unknown",
        reliability=0.99,
        cost_coefficient=0.1,
    )

    assert registry.register_tool(
        "tool_healthy",
        "web_search",
        "provider_healthy",
        reliability=0.95,
        cost_coefficient=1.0,
    )

    assert registry.update_tool_health(
        "tool_healthy",
        "healthy",
    )

    selected = (
        registry.resolve_capability(
            "web_search"
        )
    )

    assert isinstance(
        selected,
        CandidateBinding,
    )

    assert (
        selected.tool_id
        == "tool_healthy"
    )


def test_canonical_resolution_contract():
    registry = build_registry()

    assert registry.register_tool(
        "tool_healthy",
        "web_search",
        "provider_healthy",
        reliability=0.95,
        cost_coefficient=1.0,
    )

    assert registry.update_tool_health(
        "tool_healthy",
        "healthy",
    )

    resolution = registry.resolve(
        "web_search"
    )

    assert isinstance(
        resolution,
        CapabilityResolution,
    )

    assert resolution.resolved

    assert isinstance(
        resolution.selected,
        CandidateBinding,
    )

    assert (
        resolution.capability_type
        == "web_search"
    )

    assert (
        resolution.selected.tool_id
        == "tool_healthy"
    )


def test_resolution_contract_is_immutable():
    registry = build_registry()

    resolution = registry.resolve(
        "web_search"
    )

    try:
        resolution.capability_type = (
            "changed"
        )

    except FrozenInstanceError:
        return

    raise AssertionError(
        "CapabilityResolution is mutable."
    )


def test_unresolved_capability_is_explicit():
    registry = build_registry()

    resolution = registry.resolve(
        "missing_capability"
    )

    assert isinstance(
        resolution,
        CapabilityResolution,
    )

    assert not resolution.resolved

    assert (
        resolution.selected
        is None
    )


def test_legacy_resolution_compatibility():
    registry = build_registry()

    assert registry.register_tool(
        "tool_healthy",
        "web_search",
        "provider_healthy",
        reliability=0.95,
        cost_coefficient=1.0,
    )

    assert registry.update_tool_health(
        "tool_healthy",
        "healthy",
    )

    selected = (
        registry.resolve_capability(
            "web_search"
        )
    )

    assert isinstance(
        selected,
        CandidateBinding,
    )

    assert (
        selected.tool_id
        == "tool_healthy"
    )


def test_resolution_is_execution_agnostic():
    from pathlib import Path

    text = Path(
        "core/capabilities/registry.py"
    ).read_text(
        encoding="utf-8"
    )

    start = text.index(
        "    def resolve("
    )

    end = text.index(
        "    def resolve_capability(",
        start,
    )

    method = text[
        start:end
    ]

    for forbidden in (
        ".execute(",
        ".run(",
        ".invoke(",
        "tool_registry.execute",
    ):
        assert (
            forbidden
            not in method
        )

    assert (
        "self.resolve_capability("
        in method
    )

    assert (
        "CapabilityResolution("
        in method
    )


def run_tests():
    tests = [
        test_capability_registration,
        test_schema_validation,
        test_deterministic_candidate_ranking,
        test_health_aware_ranking,
        test_capability_resolution,
        test_canonical_resolution_contract,
        test_resolution_contract_is_immutable,
        test_unresolved_capability_is_explicit,
        test_legacy_resolution_compatibility,
        test_resolution_is_execution_agnostic,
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
        "Tests:",
        len(tests),
    )

    print(
        "Failures:",
        len(failures),
    )

    assert not failures, failures

    print()

    print(
        "PASS: IMP-007 canonical "
        "capability registry contract "
        "is stable."
    )


if __name__ == "__main__":
    run_tests()
