from pathlib import Path


def test_mark021a_composition_contract():
    path = Path(
        "core/kernel/bootstrap/service_registration.py"
    )

    source = path.read_text(
        encoding="utf-8"
    )

    assert (
        "from core.capabilities.runtime_profile import"
        in source
    )

    assert (
        "capability_profile = RuntimeCapabilityProfile("
        in source
    )

    assert (
        "capability_registry=capability_registry"
        in source
    )

    assert (
        "tool_registry=tool_registry"
        in source
    )

    assert (
        "permission_manager=permission_manager"
        in source
    )

    assert (
        "runtime.capability_profile = capability_profile"
        in source
    )

    assert (
        "agent_loop.capability_profile = capability_profile"
        in source
    )

    assert (
        '"runtime_capability_profile"'
        in source
    )

    assert (
        source.count(
            "capability_profile = RuntimeCapabilityProfile("
        )
        == 1
    )

    assert (
        source.count(
            "runtime.capability_profile = capability_profile"
        )
        == 1
    )

    assert (
        source.count(
            "agent_loop.capability_profile = capability_profile"
        )
        == 1
    )
