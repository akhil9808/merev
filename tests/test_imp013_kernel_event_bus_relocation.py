"""
IMP-013 Step 2K acceptance tests.

Validates canonical EventBus relocation into the kernel namespace
while preserving the legacy import path.

Contracts:

1. Canonical EventBus lives under core.kernel.events.
2. Legacy core.events.event_bus resolves to the same EventBus class.
3. Canonical EventBus remains transport agnostic.
4. Canonical EventBus contains no forbidden upward dependencies.
5. Existing public EventBus behavior remains available.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

CANONICAL_EVENT_BUS = (
    ROOT
    / "core"
    / "kernel"
    / "events"
    / "event_bus.py"
)

LEGACY_EVENT_BUS = (
    ROOT
    / "core"
    / "events"
    / "event_bus.py"
)


def _canonical_imports() -> list[str]:
    source = CANONICAL_EVENT_BUS.read_text(
        encoding="utf-8"
    )

    tree = ast.parse(source)

    imports: list[str] = []

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):

            for alias in node.names:
                imports.append(alias.name)

        elif isinstance(node, ast.ImportFrom):

            if node.module:
                imports.append(node.module)

    return imports


def test_canonical_kernel_event_bus_exists():
    assert CANONICAL_EVENT_BUS.exists()


def test_legacy_event_bus_path_still_exists():
    assert LEGACY_EVENT_BUS.exists()


def test_legacy_import_resolves_to_canonical_event_bus():

    from core.events.event_bus import (
        EventBus as LegacyEventBus,
    )

    from core.kernel.events.event_bus import (
        EventBus as CanonicalEventBus,
    )

    assert LegacyEventBus is CanonicalEventBus


def test_kernel_events_package_exports_canonical_event_bus():

    from core.kernel.events import EventBus

    from core.kernel.events.event_bus import (
        EventBus as CanonicalEventBus,
    )

    assert EventBus is CanonicalEventBus


def test_canonical_event_bus_preserves_required_public_interfaces():

    from core.kernel.events.event_bus import EventBus

    required = {
        "publish",
        "subscribe",
        "unsubscribe",
        "retrieve_dlq_events",
    }

    missing = {
        name
        for name in required
        if not hasattr(EventBus, name)
    }

    assert not missing, (
        "Canonical EventBus is missing required "
        f"interfaces: {sorted(missing)}"
    )


def test_canonical_event_bus_has_no_forbidden_upward_dependencies():

    imports = _canonical_imports()

    forbidden_prefixes = (
        "core.kernel.execution",
        "kernel.execution",
        "core.kernel.planner",
        "kernel.planner",
        "tools",
        "providers",
    )

    violations = [
        module
        for module in imports
        if module.startswith(
            forbidden_prefixes
        )
    ]

    assert not violations, (
        "Canonical EventBus contains forbidden "
        f"architecture imports: {violations}"
    )


def test_canonical_event_bus_does_not_embed_transport_dependencies():

    imports = _canonical_imports()

    forbidden_transports = (
        "kafka",
        "confluent_kafka",
        "pika",
        "rabbitmq",
        "redis",
    )

    violations = [
        module
        for module in imports
        if module == forbidden_transports
        or module.startswith(
            tuple(
                name + "."
                for name in forbidden_transports
            )
        )
    ]

    assert not violations, (
        "EventBus must remain transport agnostic. "
        f"Found: {violations}"
    )


def test_legacy_module_is_only_a_compatibility_boundary():

    source = LEGACY_EVENT_BUS.read_text(
        encoding="utf-8"
    )

    assert (
        "core.kernel.events.event_bus"
        in source
    )

    assert (
        "class EventBus"
        not in source
    )


def test_canonical_event_bus_is_actual_implementation():

    from core.kernel.events.event_bus import EventBus

    source_file = inspect.getsourcefile(
        EventBus
    )

    assert source_file is not None

    normalized = Path(
        source_file
    ).resolve()

    assert normalized == (
        CANONICAL_EVENT_BUS.resolve()
    )
