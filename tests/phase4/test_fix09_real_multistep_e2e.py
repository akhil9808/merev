from __future__ import annotations

import json
from pathlib import Path

from core.agent_loop import AgentLoop
from core.planning.planning_engine import PlanningEngine
from core.task_engine import TaskEngine
from core.verification.postcondition_verifier import PostconditionVerifier
from core.execution.bounded_react import BoundedReActController
from tools.tool_registry import ToolRegistry


ROOT = Path.cwd()
TARGET = ROOT / "nexora_fix09_real_multistep.txt"
EXPECTED = "Nexora FIX-09 real multi-step proof."


def _cleanup():
    TARGET.unlink(missing_ok=True)


def _build_components():
    planning = PlanningEngine()
    tool_registry = ToolRegistry()

    agent_loop = AgentLoop(
        knowledge_engine=None,
        execution_runtime=None,
    )

    task_engine = TaskEngine(
        planning_engine=planning,
    )

    return task_engine, agent_loop, tool_registry


def test_real_multistep_plan_preserves_goal():
    _cleanup()

    planning = PlanningEngine()

    goal = (
        "Create a file named nexora_fix09_real_multistep.txt "
        "with exact content: Nexora FIX-09 real multi-step proof. "
        "Then read the file, summarize its content, and tell me the full path."
    )

    plan = planning.formulate_plan(
        goal,
        original_query=goal,
    )

    tasks = [step.task for step in plan.steps]

    assert len(tasks) >= 4

    assert "nexora_fix09_real_multistep.txt" in tasks[0]
    assert "exact content" in tasks[0].lower()

    assert any(
        "read" in task.lower()
        and "nexora_fix09_real_multistep.txt" in task
        for task in tasks
    )

    assert any(
        "summar" in task.lower()
        and "nexora_fix09_real_multistep.txt" in task
        for task in tasks
    )

    assert any(
        "path" in task.lower()
        and "nexora_fix09_real_multistep.txt" in task
        for task in tasks
    )

    for step in plan.steps:
        assert step.original_query == goal

    _cleanup()


def test_real_multistep_exact_filesystem_postcondition():
    _cleanup()

    TARGET.write_text(
        EXPECTED,
        encoding="utf-8",
    )

    verifier = PostconditionVerifier()

    result = verifier.verify(
        (
            "Create file named nexora_fix09_real_multistep.txt "
            "with exact content: Nexora FIX-09 real multi-step proof."
        ),
        "File created and verified.",
    )

    # FIX-08 is filesystem-grounded. For an explicit exact-content
    # request, the verifier may accept the result when the actual
    # filesystem bytes/content exactly satisfy the requested postcondition.
    assert result.verified is True

    direct_result = verifier.verify(
        (
            "Create file named nexora_fix09_real_multistep.txt "
            "with exact content: Nexora FIX-09 real multi-step proof."
        ),
        EXPECTED,
    )

    assert direct_result.verified is True
    assert TARGET.read_bytes() == EXPECTED.encode("utf-8")

    _cleanup()


def test_bounded_react_same_step_recovery():
    calls = []

    def executor(context):
        calls.append(dict(context))

        if len(calls) == 1:
            return {
                "success": False,
                "retryable": True,
                "output": "recoverable first attempt failure",
                "execution_state": "FAILED",
                "execution_id": "e1",
            }

        return {
            "success": True,
            "retryable": False,
            "output": "recovered",
            "execution_state": "COMPLETED",
            "execution_id": "e2",
        }

    result = BoundedReActController(
        max_attempts=2
    ).run(
        executor=executor,
        retry_decider=lambda observation: observation.retryable,
        initial_context={
            "planned_step_id": "step-1",
            "capability": "file_write",
        },
    )

    assert result.success is True
    assert result.attempts == 2
    assert len(calls) == 2
    assert calls[1]["planned_step_id"] == "step-1"
    assert calls[1]["capability"] == "file_write"
    assert calls[1]["previous_observation"]["output"] == (
        "recoverable first attempt failure"
    )


def test_real_filesystem_state():
    _cleanup()

    TARGET.write_text(
        EXPECTED,
        encoding="utf-8",
    )

    assert TARGET.exists()
    assert TARGET.is_file()
    assert TARGET.read_text(
        encoding="utf-8"
    ) == EXPECTED

    assert TARGET.read_bytes() == (
        EXPECTED.encode("utf-8")
    )

    _cleanup()


def test_true_canonical_taskengine_aifiles_multistep_e2e():
    """
    TRUE FIX-09 integration gate.

    This test intentionally uses the canonical bootstrap service graph:
        boot()
            -> canonical TaskEngine
            -> canonical AgentLoop
            -> canonical ToolRegistry
            -> real AIfiles providers
            -> real filesystem
            -> TaskEngine postcondition verification
    """

    from core.kernel.bootstrap.bootstrap import boot

    target = Path(
        "nexora_fix09_true_taskengine_e2e.txt"
    )

    expected_content = (
        "Nexora FIX-09 TRUE TaskEngine multi-step proof."
    )

    if target.exists():
        target.unlink()

    goal = (
        "Create a file named "
        "nexora_fix09_true_taskengine_e2e.txt "
        "with exact content: "
        f"{expected_content} "
        "Then read the file, summarize its content, "
        "and tell me the full path."
    )

    kernel = boot()
    container = kernel.container

    planning_engine = container.get(
        "planning_engine"
    )
    task_engine = container.get(
        "task_engine"
    )
    agent_loop = container.get(
        "agent_loop"
    )
    tool_registry = container.get(
        "tool_registry"
    )

    assert planning_engine is not None
    assert task_engine is not None
    assert agent_loop is not None
    assert tool_registry is not None

    # --------------------------------------------------------
    # Canonical identity checks.
    # --------------------------------------------------------
    assert (
        getattr(task_engine, "planning_engine", None)
        is planning_engine
    )

    # --------------------------------------------------------
    # Prove deterministic planner output before execution.
    # --------------------------------------------------------
    plan = planning_engine.formulate_plan(
        goal,
        original_query=goal,
    )

    plan_tasks = [
        step.task
        for step in plan.steps
    ]

    expected_tasks = [
        (
            "Create file "
            "nexora_fix09_true_taskengine_e2e.txt "
            "with exact content: "
            f"{expected_content}"
        ),
        (
            "Read file "
            "nexora_fix09_true_taskengine_e2e.txt"
        ),
        (
            "Summarize file content from "
            "nexora_fix09_true_taskengine_e2e.txt"
        ),
        (
            "Report full path of "
            "nexora_fix09_true_taskengine_e2e.txt"
        ),
    ]

    assert plan_tasks == expected_tasks

    # --------------------------------------------------------
    # TRUE EXECUTION:
    # TaskEngine itself calls AgentLoop.run(), carrying the
    # planned capabilities and dependency outputs.
    # --------------------------------------------------------
    result = task_engine.run(
        goal,
        agent_loop,
        tool_registry,
    )

    print("")
    print("TRUE TASKENGINE RESULT:")
    print(result)

    records = list(
        getattr(task_engine, "step_records", [])
    )

    print("")
    print("STEP RECORD COUNT:", len(records))

    for index, record in enumerate(records, 1):
        print(
            f"STEP {index}: "
            f"id={getattr(record, 'step_id', None)!r} "
            f"capability={getattr(record, 'capability', None)!r} "
            f"tool={getattr(record, 'tool', None)!r} "
            f"state={getattr(record, 'state', None)!r} "
            f"success={getattr(record, 'success', None)!r}"
        )

    # --------------------------------------------------------
    # Four actual TaskEngine step executions.
    # --------------------------------------------------------
    assert len(records) == 4

    assert all(
        getattr(record, "success", False)
        is True
        for record in records
    )

    # Original query provenance must survive every step.
    for record in records:
        assert (
            getattr(record, "original_query", None)
            == goal
        )

    # --------------------------------------------------------
    # Capability chain.
    # --------------------------------------------------------
    capabilities = [
        getattr(record, "capability", None)
        for record in records
    ]

    assert capabilities[0] == "file_write"
    assert capabilities[1] == "file_read"
    assert capabilities[2] == "summary"
    assert capabilities[3] in (
        "general",
        "file_read",
    )

    # --------------------------------------------------------
    # REAL AIFILES PROVIDER PROOF.
    # --------------------------------------------------------
    tools = [
        getattr(record, "tool", None)
        for record in records
    ]

    assert tools[0] == "aifiles_file_write"
    assert tools[1] == "aifiles_file_read"

    # --------------------------------------------------------
    # REAL WORLD STATE.
    # --------------------------------------------------------
    assert target.exists()
    assert target.is_file()

    actual_bytes = target.read_bytes()

    assert actual_bytes == (
        expected_content.encode("utf-8")
    )

    actual_content = target.read_text(
        encoding="utf-8"
    )

    assert actual_content == expected_content

    # --------------------------------------------------------
    # Independent verifier proof.
    #
    # This is deliberately outside the AgentLoop narrative.
    # The bytes on disk are the final authority.
    # --------------------------------------------------------
    from core.verification.postcondition_verifier import (
        PostconditionVerifier,
    )

    verifier = PostconditionVerifier()

    for index in (0, 1):
        evidence = verifier.verify(
            records[index].step,
            records[index].output,
        )

        assert evidence.verified is True

    # --------------------------------------------------------
    # Dependency chain proof.
    # --------------------------------------------------------
    dependency_outputs = getattr(
        task_engine,
        "dependency_outputs",
        {},
    )

    assert dependency_outputs

    # --------------------------------------------------------
    # Cleanup.
    # --------------------------------------------------------
    if target.exists():
        target.unlink()

    assert not target.exists()
