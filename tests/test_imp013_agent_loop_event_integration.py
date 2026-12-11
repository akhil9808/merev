from pathlib import Path
from uuid import UUID

from core.events.schemas import EventType


AGENT_LOOP_PATH = Path("core/agent_loop.py")


def _source() -> str:
    return AGENT_LOOP_PATH.read_text(
        encoding="utf-8-sig"
    )


def test_agent_loop_imports_canonical_event_contract():
    source = _source()

    assert (
        "from core.events.event_bus import EventBus"
        in source
    )
    assert (
        "from core.events.schemas import Event, EventType"
        in source
    )


def test_agent_loop_accepts_injected_event_bus():
    source = _source()

    assert "event_bus=None" in source
    assert "self.event_bus = event_bus" in source


def test_agent_loop_defines_step_event_publisher():
    source = _source()

    assert "def _publish_step_event(" in source
    assert "Event(" in source
    assert "self.event_bus.publish(event)" in source


def test_step_started_is_published():
    source = _source()

    assert (
        "EventType.STEP_STARTED"
        in source
    )


def test_step_completed_is_published():
    source = _source()

    assert (
        "EventType.STEP_COMPLETED"
        in source
    )


def test_step_failed_is_published():
    source = _source()

    assert (
        "EventType.STEP_FAILED"
        in source
    )


def test_step_events_include_execution_identity():
    source = _source()

    assert '"step_index": step_index' in source
    assert '"execution_id": execution_id' in source


def test_step_events_include_canonical_identity_fields():
    source = _source()

    assert "task_id=task_id" in source
    assert "session_id=session_id" in source
    assert "correlation_id=correlation_id" in source
    assert "causation_id=causation_id" in source


def test_agent_loop_uses_uuid_event_identity():
    source = _source()

    assert "event_session_id = uuid5(UUID(" in source
    assert "event_correlation_id = event_task_id" in source


def test_step_started_precedes_execute_step_call():
    source = _source()

    started = source.index(
        "EventType.STEP_STARTED"
    )

    execute = source.index(
        "result = self._execute_step(",
        started,
    )

    assert started < execute


def test_terminal_event_follows_execute_step_call():
    source = _source()

    execute = source.index(
        "result = self._execute_step("
    )

    completed = source.index(
        "EventType.STEP_COMPLETED",
        execute,
    )

    failed = source.index(
        "EventType.STEP_FAILED",
        execute,
    )

    assert execute < completed
    assert execute < failed


def test_event_types_are_canonical():
    assert (
        EventType.STEP_STARTED.value
        == "STEP_STARTED"
    )
    assert (
        EventType.STEP_COMPLETED.value
        == "STEP_COMPLETED"
    )
    assert (
        EventType.STEP_FAILED.value
        == "STEP_FAILED"
    )


def test_event_publishing_is_optional():
    source = _source()

    assert "if self.event_bus is None:" in source
    assert "return False" in source


def test_existing_reflection_path_remains_present():
    source = _source()

    assert (
        "self.reflection_engine.evaluate_trace("
        in source
    )


def test_existing_execution_runtime_path_remains_present():
    source = _source()

    assert (
        "self.runtime.register_context("
        in source
    )
    assert (
        "self.runtime.transition("
        in source
    )
    assert (
        "self.runtime.remove_context("
        in source
    )