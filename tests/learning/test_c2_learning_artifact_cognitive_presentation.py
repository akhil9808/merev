import core.cognition.cognitive_pipeline as cognitive_pipeline_module

from core.cognition.cognitive_pipeline import CognitivePipeline
from core.cognition.cognitive_state import CognitiveState
from core.cognition.pipeline_context import PipelineContext


class FakeMemoryOrchestrator:
    def __init__(self, memory_context=None):
        self.memory_context = (
            memory_context
            if memory_context is not None
            else {
                "relevant_memories": [],
                "knowledge": [],
            }
        )

    def build_context(self, user_input):
        return dict(self.memory_context)


def _pipeline(memory_context=None):
    pipeline = object.__new__(CognitivePipeline)

    pipeline.memory_orchestrator = FakeMemoryOrchestrator(
        memory_context
    )

    pipeline.planning_engine = None
    pipeline.capability_registry = None

    return pipeline


def _state():
    return CognitiveState(
        user_input="Complete the workflow.",
        goal="Complete the workflow.",
        intent="workflow",
    )


def test_c2_context_metadata_can_carry_learning_artifacts():
    pipeline = _pipeline()

    context = PipelineContext(
        metadata={
            "learning_artifacts": [
                {
                    "lesson": "Use the validated workflow.",
                    "artifact_id": "artifact:alpha",
                }
            ]
        }
    )

    original_reason = pipeline._reason

    captured = {}

    def fake_reason(state):
        captured["memory_context"] = state.reasoning_output[
            "memory_context"
        ]

    pipeline._reason = fake_reason

    try:
        pipeline.prepare_cognitive_context(
            "Complete the workflow.",
            context=context,
        )
    finally:
        pipeline._reason = original_reason

    memory_context = captured["memory_context"]

    assert (
        memory_context["learning_artifacts"]
        == [
            {
                "lesson": "Use the validated workflow.",
                "artifact_id": "artifact:alpha",
            }
        ]
    )


def test_c2_learning_artifact_identity_is_preserved_exactly():
    pipeline = _pipeline()

    artifact_record = {
        "lesson": "Use the validated workflow.",
        "artifact_id": "artifact:alpha",
    }

    context = PipelineContext(
        metadata={
            "learning_artifacts": [
                artifact_record
            ]
        }
    )

    captured = {}

    def fake_reason(state):
        captured["memory_context"] = state.reasoning_output[
            "memory_context"
        ]

    original_reason = pipeline._reason
    pipeline._reason = fake_reason

    try:
        pipeline.prepare_cognitive_context(
            "Complete the workflow.",
            context=context,
        )
    finally:
        pipeline._reason = original_reason

    presented = captured[
        "memory_context"
    ]["learning_artifacts"]

    assert presented[0]["artifact_id"] == "artifact:alpha"
    assert presented[0]["lesson"] == "Use the validated workflow."


def test_c2_legacy_learning_artifact_without_identity_remains_usable():
    pipeline = _pipeline()

    context = PipelineContext(
        metadata={
            "learning_artifacts": [
                {
                    "lesson": "Legacy workflow lesson.",
                    "artifact_id": None,
                }
            ]
        }
    )

    captured = {}

    def fake_reason(state):
        captured["memory_context"] = state.reasoning_output[
            "memory_context"
        ]

    original_reason = pipeline._reason
    pipeline._reason = fake_reason

    try:
        pipeline.prepare_cognitive_context(
            "Complete the workflow.",
            context=context,
        )
    finally:
        pipeline._reason = original_reason

    presented = captured[
        "memory_context"
    ]["learning_artifacts"]

    assert presented == [
        {
            "lesson": "Legacy workflow lesson.",
            "artifact_id": None,
        }
    ]


def test_c2_existing_memory_context_is_preserved_when_artifacts_are_added():
    pipeline = _pipeline(
        {
            "relevant_memories": [
                "previous memory"
            ],
            "knowledge": [
                "known fact"
            ],
        }
    )

    context = PipelineContext(
        metadata={
            "learning_artifacts": [
                {
                    "lesson": "Use the validated workflow.",
                    "artifact_id": "artifact:alpha",
                }
            ]
        }
    )

    captured = {}

    def fake_reason(state):
        captured["memory_context"] = state.reasoning_output[
            "memory_context"
        ]

    original_reason = pipeline._reason
    pipeline._reason = fake_reason

    try:
        pipeline.prepare_cognitive_context(
            "Complete the workflow.",
            context=context,
        )
    finally:
        pipeline._reason = original_reason

    memory_context = captured["memory_context"]

    assert memory_context["relevant_memories"] == [
        "previous memory"
    ]

    assert memory_context["knowledge"] == [
        "known fact"
    ]

    assert memory_context["learning_artifacts"] == [
        {
            "lesson": "Use the validated workflow.",
            "artifact_id": "artifact:alpha",
        }
    ]


def test_c2_no_learning_artifact_metadata_does_not_create_artifacts():
    pipeline = _pipeline()

    context = PipelineContext()

    captured = {}

    def fake_reason(state):
        captured["memory_context"] = state.reasoning_output[
            "memory_context"
        ]

    original_reason = pipeline._reason
    pipeline._reason = fake_reason

    try:
        pipeline.prepare_cognitive_context(
            "Complete the workflow.",
            context=context,
        )
    finally:
        pipeline._reason = original_reason

    memory_context = captured["memory_context"]

    assert "learning_artifacts" not in memory_context


def test_c2_learning_artifact_metadata_does_not_mutate_context():
    pipeline = _pipeline()

    artifacts = [
        {
            "lesson": "Use the validated workflow.",
            "artifact_id": "artifact:alpha",
        }
    ]

    context = PipelineContext(
        metadata={
            "learning_artifacts": artifacts
        }
    )

    captured = {}

    def fake_reason(state):
        captured["memory_context"] = state.reasoning_output[
            "memory_context"
        ]

    original_reason = pipeline._reason
    pipeline._reason = fake_reason

    try:
        pipeline.prepare_cognitive_context(
            "Complete the workflow.",
            context=context,
        )
    finally:
        pipeline._reason = original_reason

    assert context.metadata[
        "learning_artifacts"
    ] == artifacts


def test_c2_reasoning_prompt_receives_learning_artifact_identity():
    pipeline = _pipeline()

    state = _state()

    state.reasoning_output["memory_context"] = {
        "relevant_memories": [],
        "knowledge": [],
        "learning_artifacts": [
            {
                "lesson": "Use the validated workflow.",
                "artifact_id": "artifact:alpha",
            }
        ],
    }

    original = cognitive_pipeline_module.safe_llm_call
    captured = {}

    def fake_llm(prompt):
        captured["prompt"] = prompt

        return (
            '{'
            '"reasoning": "The validated workflow applies.",'
            '"selected_learning_artifact_ids": ["artifact:alpha"]'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    prompt = captured["prompt"]

    assert "artifact:alpha" in prompt
    assert "Use the validated workflow." in prompt


def test_c2_reasoning_can_explicitly_select_presented_artifact():
    pipeline = _pipeline()

    state = _state()

    state.reasoning_output["memory_context"] = {
        "relevant_memories": [],
        "knowledge": [],
        "learning_artifacts": [
            {
                "lesson": "Use the validated workflow.",
                "artifact_id": "artifact:alpha",
            }
        ],
    }

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "The validated workflow applies.",'
            '"selected_learning_artifact_ids": ["artifact:alpha"]'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output[
            "selected_learning_artifact_ids"
        ]
        == ["artifact:alpha"]
    )


def test_c2_presentation_alone_does_not_create_selection():
    pipeline = _pipeline()

    state = _state()

    state.reasoning_output["memory_context"] = {
        "relevant_memories": [],
        "knowledge": [],
        "learning_artifacts": [
            {
                "lesson": "Use the validated workflow.",
                "artifact_id": "artifact:alpha",
            }
        ],
    }

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "The artifact is available, '
            'but no selection is required.",'
            '"selected_learning_artifact_ids": []'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output[
            "selected_learning_artifact_ids"
        ]
        == []
    )


def test_c2_multiple_artifacts_are_presented_without_identity_loss():
    pipeline = _pipeline()

    state = _state()

    state.reasoning_output["memory_context"] = {
        "relevant_memories": [],
        "knowledge": [],
        "learning_artifacts": [
            {
                "lesson": "Workflow A.",
                "artifact_id": "artifact:alpha",
            },
            {
                "lesson": "Workflow B.",
                "artifact_id": "artifact:beta",
            },
        ],
    }

    original = cognitive_pipeline_module.safe_llm_call
    captured = {}

    def fake_llm(prompt):
        captured["prompt"] = prompt

        return (
            '{'
            '"reasoning": "Both workflows are available.",'
            '"selected_learning_artifact_ids": []'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    prompt = captured["prompt"]

    assert "artifact:alpha" in prompt
    assert "artifact:beta" in prompt
    assert "Workflow A." in prompt
    assert "Workflow B." in prompt


def test_c2_unrelated_metadata_does_not_become_selection():
    pipeline = _pipeline()

    state = _state()

    state.reasoning_output["memory_context"] = {
        "relevant_memories": [],
        "knowledge": [],
        "learning_artifacts": [
            {
                "lesson": "Workflow A.",
                "artifact_id": "artifact:alpha",
            }
        ],
        "selected_tool": "browser_agent",
        "selected_provider": "example",
    }

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "No artifact is selected.",'
            '"selected_learning_artifact_ids": []'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output[
            "selected_learning_artifact_ids"
        ]
        == []
    )


def test_c2_presented_identity_is_not_equivalent_to_memory_use():
    pipeline = _pipeline()

    state = _state()

    state.reasoning_output["memory_context"] = {
        "relevant_memories": [],
        "knowledge": [],
        "learning_artifacts": [
            {
                "lesson": "Workflow A.",
                "artifact_id": "artifact:alpha",
            }
        ],
    }

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "Workflow A is visible as context.",'
            '"selected_learning_artifact_ids": []'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    # Presentation is contextual evidence only.
    # It must not silently become a selection.
    assert (
        state.reasoning_output[
            "selected_learning_artifact_ids"
        ]
        == []
    )
