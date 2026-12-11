"""
IMP-007 capability resolution pipeline integration tests.

Validates:
- CognitivePipeline accepts a CapabilityRegistry
- canonical planning remains capability-oriented
- planned capabilities are resolved through CapabilityRegistry
- resolution metadata is exposed through plan observability
- execution plan compatibility remains unchanged
- capability discovery does not execute tools
"""

from core.capabilities.registry import (
    CapabilityRegistry,
    CapabilitySchema,
)
from core.cognition.cognitive_pipeline import (
    CognitivePipeline,
)
from core.cognition.cognitive_state import (
    CognitiveState,
)
from core.planning.planning_engine import (
    PlanningEngine,
)


class RecordingCapabilityRegistry(
    CapabilityRegistry
):
    """
    CapabilityRegistry test double that records resolution
    requests while preserving canonical registry behavior.
    """

    def __init__(self):
        super().__init__()

        self.resolution_requests = []


    def resolve(
        self,
        capability_type,
    ):
        self.resolution_requests.append(
            capability_type
        )

        return super().resolve(
            capability_type
        )


def build_registry():
    registry = (
        RecordingCapabilityRegistry()
    )

    capability_types = [
        "research",
        "summarization",
        "analysis",
        "general",
    ]

    for capability_type in (
        capability_types
    ):

        registry.register_capability(
            CapabilitySchema(
                capability_type=(
                    capability_type
                ),
                input_schema={
                    "type": "object",
                },
                output_schema={
                    "type": "object",
                },
            )
        )

        registry.register_tool(
            tool_id=(
                f"{capability_type}_tool"
            ),
            capability_type=(
                capability_type
            ),
            provider_id=(
                "test_provider"
            ),
            reliability=0.95,
            cost_coefficient=1.0,
        )

    return registry


def build_planning_engine():
    return PlanningEngine()


class FakeWorkerManager:
    """Minimal WorkerManager test double for pipeline testing."""

    def list_workers(self):
        return ["research_worker", "summary_worker", "analysis_worker"]

    def worker_exists(self, worker_name):
        return worker_name in self.list_workers()


def build_state():
    state = CognitiveState(
        user_input=(
            "Research AI agents and "
            "summarize findings"
        )
    )

    state.intent = "research"

    state.goal = (
        "Handle user request: "
        "Research AI agents and "
        "summarize findings"
    )

    state.reasoning_output[
        "memory_context"
    ] = {}

    return state


def test_pipeline_accepts_capability_registry():
    registry = build_registry()

    planning_engine = build_planning_engine()

    pipeline = CognitivePipeline(
        capability_registry=registry,
        planning_engine=planning_engine,
    )

    assert (
        pipeline.capability_registry
        is registry
    )


def test_pipeline_resolves_planned_capabilities():
    registry = build_registry()

    planning_engine = build_planning_engine()

    pipeline = CognitivePipeline(
        capability_registry=registry,
        planning_engine=planning_engine,
        worker_manager=FakeWorkerManager(),
    )

    state = build_state()

    pipeline._plan(
        state
    )

    assert (
        registry.resolution_requests
    )

    plan_output = (
        state.reasoning_output[
            "plan_output"
        ]
    )

    resolutions = (
        plan_output[
            "capability_resolutions"
        ]
    )

    assert resolutions

    assert len(
        resolutions
    ) == len(
        registry.resolution_requests
    )

    assert all(
        "step_id" in item
        for item in resolutions
    )

    assert all(
        "capability" in item
        for item in resolutions
    )


def test_pipeline_resolution_is_observability_only():
    registry = build_registry()

    planning_engine = build_planning_engine()

    pipeline = CognitivePipeline(
        capability_registry=registry,
        planning_engine=planning_engine,
        worker_manager=FakeWorkerManager(),
    )

    state = build_state()

    pipeline._plan(
        state
    )

    assert state.execution_plan

    assert all(
        isinstance(
            step,
            dict,
        )
        for step in state.execution_plan
    )

    assert all(
        "step" in step
        and "action" in step
        and "source" in step
        for step in state.execution_plan
    )

    assert all(
        step["source"]
        == "planning_engine"
        for step in state.execution_plan
    )


def test_pipeline_without_registry_remains_compatible():
    planning_engine = build_planning_engine()

    pipeline = CognitivePipeline(
        planning_engine=planning_engine,
        worker_manager=FakeWorkerManager(),
    )

    state = build_state()

    pipeline._plan(
        state
    )

    assert state.execution_plan

    plan_output = (
        state.reasoning_output[
            "plan_output"
        ]
    )

    assert (
        plan_output[
            "capability_resolutions"
        ]
        == []
    )


def run_tests():
    tests = [
        test_pipeline_accepts_capability_registry,
        test_pipeline_resolves_planned_capabilities,
        test_pipeline_resolution_is_observability_only,
        test_pipeline_without_registry_remains_compatible,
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
        "PASS: IMP-007 capability "
        "pipeline integration is stable."
    )


if __name__ == "__main__":
    run_tests()
