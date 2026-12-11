from types import SimpleNamespace

import core.agent_loop as agent_loop_module
from core.agent_loop import AgentLoop


def make_loop():
    loop = object.__new__(AgentLoop)

    loop.cognitive_pipeline = None
    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    return loop


class FakeCognitivePipeline:
    def __init__(self, captured):
        self.captured = captured

    def prepare_cognitive_context(
        self,
        user_input,
        context=None,
    ):
        self.captured["user_input"] = user_input
        self.captured["context"] = context

        return SimpleNamespace(
            reasoning_output={
                "reasoning": "Cognitive reasoning.",
                "selected_learning_artifact_ids": [],
            }
        )


def test_c2_agentloop_passes_learning_artifacts_to_cognitive_pipeline():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    # This represents approved/available artifact identity
    # already established by the learning/retrieval boundary.
    loop._active_lesson_planning_context = [
        {
            "lesson": "Use the validated workflow.",
            "artifact_id": "artifact:alpha",
        },
        {
            "lesson": "Use the fallback workflow.",
            "artifact_id": "artifact:beta",
        },
    ]

    # The helper under test is expected to perform the
    # AgentLoop -> CognitivePipeline context construction.
    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    context = captured["context"]

    assert context is not None
    assert isinstance(
        context.metadata,
        dict,
    )

    assert context.metadata[
        "learning_artifacts"
    ] == [
        {
            "lesson": "Use the validated workflow.",
            "artifact_id": "artifact:alpha",
        },
        {
            "lesson": "Use the fallback workflow.",
            "artifact_id": "artifact:beta",
        },
    ]


def test_c2_agentloop_preserves_artifact_identity_in_runtime_handoff():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = [
        {
            "lesson": "Validated strategy.",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    context = captured["context"]

    artifacts = context.metadata[
        "learning_artifacts"
    ]

    assert len(artifacts) == 1
    assert artifacts[0][
        "artifact_id"
    ] == "artifact:alpha"


def test_c2_agentloop_runtime_handoff_preserves_lesson_text():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = [
        {
            "lesson": "Use the validated workflow.",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    context = captured["context"]

    assert context.metadata[
        "learning_artifacts"
    ][0]["lesson"] == (
        "Use the validated workflow."
    )


def test_c2_agentloop_does_not_invent_learning_artifacts():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = []

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    context = captured["context"]

    assert (
        "learning_artifacts"
        not in context.metadata
    )


def test_c2_agentloop_missing_learning_context_fails_closed():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    if hasattr(
        loop,
        "_active_lesson_planning_context",
    ):
        del loop._active_lesson_planning_context

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    context = captured["context"]

    assert (
        "learning_artifacts"
        not in context.metadata
    )


def test_c2_agentloop_does_not_use_plan_identity_as_selection():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = []

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    context = captured["context"]

    assert (
        "learning_artifacts"
        not in context.metadata
    )

    assert loop._active_plan_identity_context == [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]


def test_c2_agentloop_runtime_handoff_does_not_select_artifacts():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = [
        {
            "lesson": "Validated strategy.",
            "artifact_id": "artifact:alpha",
        }
    ]

    result = loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    # Handoff only. No selection mutation.
    assert result is not None
    assert getattr(
        loop,
        "_active_selected_artifact_ids",
        (),
    ) == ()


def test_c2_agentloop_runtime_handoff_preserves_user_input():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = []

    user_input = "Complete the workflow."

    loop._prepare_cognitive_context_for_run(
        user_input
    )

    assert captured[
        "user_input"
    ] == user_input


def test_c2_agentloop_runtime_handoff_without_pipeline_fails_closed():
    loop = make_loop()

    loop.cognitive_pipeline = None

    loop._active_lesson_planning_context = [
        {
            "lesson": "Validated strategy.",
            "artifact_id": "artifact:alpha",
        }
    ]

    result = loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    assert result is None


def test_c2_agentloop_runtime_handoff_does_not_mutate_lesson_context():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    original = [
        {
            "lesson": "Validated strategy.",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._active_lesson_planning_context = [
        dict(item)
        for item in original
    ]

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    assert (
        loop._active_lesson_planning_context
        == original
    )


def test_c2_agentloop_runtime_handoff_does_not_mutate_plan_identity():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = []

    before = [
        dict(item)
        for item in loop._active_plan_identity_context
    ]

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    assert (
        loop._active_plan_identity_context
        == before
    )


def test_c2_agentloop_runtime_handoff_uses_explicit_lesson_context_only():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = [
        {
            "lesson": "Explicit lesson.",
            "artifact_id": "artifact:explicit",
        }
    ]

    loop._prepare_cognitive_context_for_run(
        "Complete the workflow."
    )

    artifacts = captured[
        "context"
    ].metadata.get(
        "learning_artifacts",
        [],
    )

    assert artifacts == [
        {
            "lesson": "Explicit lesson.",
            "artifact_id": "artifact:explicit",
        }
    ]

    assert all(
        item["artifact_id"]
        != "artifact:alpha"
        for item in artifacts
    )


def test_c2_agentloop_runtime_handoff_keeps_pipeline_context_scoped_to_run():
    loop = make_loop()

    captured = {}

    loop.cognitive_pipeline = FakeCognitivePipeline(
        captured
    )

    loop._active_lesson_planning_context = [
        {
            "lesson": "Scoped lesson.",
            "artifact_id": "artifact:alpha",
        }
    ]

    first = loop._prepare_cognitive_context_for_run(
        "First request."
    )

    first_context = captured["context"]

    loop._active_lesson_planning_context = [
        {
            "lesson": "Second lesson.",
            "artifact_id": "artifact:beta",
        }
    ]

    second = loop._prepare_cognitive_context_for_run(
        "Second request."
    )

    second_context = captured["context"]

    assert first is not None
    assert second is not None

    assert first_context.metadata[
        "learning_artifacts"
    ] == [
        {
            "lesson": "Scoped lesson.",
            "artifact_id": "artifact:alpha",
        }
    ]

    assert second_context.metadata[
        "learning_artifacts"
    ] == [
        {
            "lesson": "Second lesson.",
            "artifact_id": "artifact:beta",
        }
    ]
