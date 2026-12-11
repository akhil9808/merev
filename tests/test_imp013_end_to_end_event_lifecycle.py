"""
IMP-013 Step 2L end-to-end acceptance tests.

This suite validates the final canonical event infrastructure contract
after relocation of EventBus into the kernel namespace.

The tests intentionally validate public architecture and integration
boundaries rather than duplicating internal EventBus unit tests.
"""

from __future__ import annotations

import ast
import importlib
import inspect
from pathlib import Path

from core.events.schemas import Event, EventType
from core.kernel.events.event_bus import EventBus


ROOT = Path(__file__).resolve().parents[1]


EXPECTED_EVENT_TYPES = {
    "TASK_STARTED",
    "TASK_COMPLETED",
    "TASK_FAILED",
    "PLAN_CREATED",
    "STEP_STARTED",
    "STEP_COMPLETED",
    "STEP_FAILED",
    "PROVIDER_SELECTED",
    "PROVIDER_FAILED",
    "TOOL_STARTED",
    "TOOL_COMPLETED",
    "MEMORY_UPDATED",
    "REFLECTION_COMPLETED",
    "LEARNING_COMPLETED",
    "CHECKPOINT_CREATED",
    "CHECKPOINT_RESTORED",
    "SYSTEM_WARNING",
    "SYSTEM_ERROR",
}


REQUIRED_EVENT_FIELDS = {
    "event_id",
    "event_type",
    "timestamp",
    "task_id",
    "session_id",
    "producer",
    "payload",
    "metadata",
    "correlation_id",
    "causation_id",
}


REQUIRED_EVENT_BUS_INTERFACES = {
    "publish",
    "subscribe",
    "unsubscribe",
    "retrieve_dlq_events",
}


REQUIRED_INTEGRATION_MODULES = {
    "core.events.learning_subscriber",
    "core.events.reflection_subscriber",
    "core.events.runtime_lifecycle",
}


REQUIRED_ACCEPTANCE_FILES = {
    "test_imp013_event_schema.py",
    "test_imp013_dlq.py",
    "test_imp013_event_bus.py",
    "test_imp013_memory_updated_integration.py",
    "test_imp013_reflection_event_integration.py",
    "test_imp013_learning_event_integration.py",
    "test_imp013_agent_loop_event_integration.py",
    "test_imp013_runtime_graceful_draining.py",
    "test_imp013_kernel_event_bus_relocation.py",
}


def _imports_for(path: Path) -> list[str]:
    source = path.read_text(
        encoding="utf-8-sig"
    )

    tree = ast.parse(source)

    imports: list[str] = []

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):

            imports.extend(
                alias.name
                for alias in node.names
            )

        elif isinstance(
            node,
            ast.ImportFrom,
        ):

            if node.module:
                imports.append(
                    node.module
                )

    return imports


def test_canonical_event_type_contract_contains_exactly_18_types():

    actual = {
        event_type.value
        for event_type in EventType
    }

    assert actual == EXPECTED_EVENT_TYPES
    assert len(actual) == 18


def test_canonical_event_schema_contains_exact_required_fields():

    actual = set(
        Event.__dataclass_fields__
    )

    assert actual == REQUIRED_EVENT_FIELDS


def test_canonical_event_bus_lives_in_kernel_namespace():

    source_file = inspect.getsourcefile(
        EventBus
    )

    assert source_file is not None

    expected = (
        ROOT
        / "core"
        / "kernel"
        / "events"
        / "event_bus.py"
    ).resolve()

    assert Path(
        source_file
    ).resolve() == expected


def test_legacy_event_bus_import_resolves_to_canonical_class():

    from core.events.event_bus import (
        EventBus as LegacyEventBus,
    )

    from core.kernel.events.event_bus import (
        EventBus as CanonicalEventBus,
    )

    assert LegacyEventBus is CanonicalEventBus


def test_kernel_events_package_exports_canonical_event_bus():

    from core.kernel.events import (
        EventBus as PackageEventBus,
    )

    from core.kernel.events.event_bus import (
        EventBus as CanonicalEventBus,
    )

    assert PackageEventBus is CanonicalEventBus


def test_event_bus_preserves_required_public_interfaces():

    missing = {
        name
        for name in REQUIRED_EVENT_BUS_INTERFACES
        if not hasattr(
            EventBus,
            name,
        )
    }

    assert not missing, (
        "Canonical EventBus is missing required "
        f"public interfaces: {sorted(missing)}"
    )


def test_event_integration_modules_are_importable():

    failures = {}

    for module_name in sorted(
        REQUIRED_INTEGRATION_MODULES
    ):

        try:
            importlib.import_module(
                module_name
            )

        except Exception as exc:
            failures[module_name] = repr(
                exc
            )

    assert not failures, (
        "IMP-013 integration modules failed "
        f"to import: {failures}"
    )


def test_all_required_imp013_event_acceptance_suites_exist():

    tests_dir = ROOT / "tests"

    missing = {
        filename
        for filename
        in REQUIRED_ACCEPTANCE_FILES
        if not (
            tests_dir
            / filename
        ).exists()
    }

    assert not missing, (
        "Required IMP-013 event acceptance "
        f"suites missing: {sorted(missing)}"
    )


def test_canonical_event_bus_has_no_forbidden_upward_dependencies():

    event_bus_path = (
        ROOT
        / "core"
        / "kernel"
        / "events"
        / "event_bus.py"
    )

    imports = _imports_for(
        event_bus_path
    )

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
        f"upward dependencies: {violations}"
    )


def test_canonical_event_bus_remains_transport_agnostic():

    event_bus_path = (
        ROOT
        / "core"
        / "kernel"
        / "events"
        / "event_bus.py"
    )

    imports = _imports_for(
        event_bus_path
    )

    forbidden_transports = (
        "kafka",
        "confluent_kafka",
        "pika",
        "rabbitmq",
        "redis",
    )

    violations = []

    for module in imports:

        for transport in forbidden_transports:

            if (
                module == transport
                or module.startswith(
                    transport + "."
                )
            ):
                violations.append(
                    module
                )

    assert not violations, (
        "Canonical EventBus must remain "
        "transport agnostic. "
        f"Found: {violations}"
    )


def test_legacy_event_bus_module_remains_compatibility_only():

    legacy_path = (
        ROOT
        / "core"
        / "events"
        / "event_bus.py"
    )

    source = legacy_path.read_text(
        encoding="utf-8-sig"
    )

    assert (
        "core.kernel.events.event_bus"
        in source
    )

    assert "class EventBus" not in source


def test_event_schema_remains_transport_independent():

    schema_path = (
        ROOT
        / "core"
        / "events"
        / "schemas.py"
    )

    imports = _imports_for(
        schema_path
    )

    forbidden = (
        "kafka",
        "confluent_kafka",
        "pika",
        "rabbitmq",
        "redis",
        "requests",
        "httpx",
    )

    violations = [
        module
        for module in imports
        if module.startswith(
            forbidden
        )
    ]

    assert not violations, (
        "Canonical event schema contains "
        f"transport dependencies: {violations}"
    )