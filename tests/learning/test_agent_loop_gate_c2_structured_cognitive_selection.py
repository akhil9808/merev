import core.cognition.cognitive_pipeline as cognitive_pipeline_module

from core.cognition.cognitive_pipeline import CognitivePipeline
from core.cognition.cognitive_state import CognitiveState


def _pipeline_without_bootstrap():
    pipeline = object.__new__(CognitivePipeline)
    return pipeline


def _state():
    state = CognitiveState(
        user_input="Complete the workflow.",
        goal="Complete the workflow.",
        intent="workflow",
    )

    state.reasoning_output = {
        "memory_context": {
            "relevant_memories": [],
            "knowledge": [],
        }
    }

    return state


def test_gate_c2_reasoning_structured_response_extracts_explicit_selection():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "The indexed workflow is applicable.",'
            '"selected_learning_artifact_ids": ["artifact:alpha"]'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["reasoning"]
        == "The indexed workflow is applicable."
    )

    assert (
        state.reasoning_output[
            "selected_learning_artifact_ids"
        ]
        == ["artifact:alpha"]
    )


def test_gate_c2_reasoning_supports_multiple_explicit_selections():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "Both learned strategies apply.",'
            '"selected_learning_artifact_ids": '
            '["artifact:alpha", "artifact:beta"]'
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
        == [
            "artifact:alpha",
            "artifact:beta",
        ]
    )


def test_gate_c2_reasoning_missing_selection_means_no_selection():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "No learned strategy is required."'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["reasoning"]
        == "No learned strategy is required."
    )

    assert (
        state.reasoning_output.get(
            "selected_learning_artifact_ids",
            []
        )
        == []
    )


def test_gate_c2_reasoning_does_not_parse_artifact_from_reasoning_text():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": '
            '"Use artifact:alpha because it is relevant."'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["reasoning"]
        == "Use artifact:alpha because it is relevant."
    )

    assert (
        state.reasoning_output.get(
            "selected_learning_artifact_ids",
            []
        )
        == []
    )


def test_gate_c2_reasoning_invalid_selection_type_means_no_selection():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "Use the learned strategy.",'
            '"selected_learning_artifact_ids": "artifact:alpha"'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["reasoning"]
        == "Use the learned strategy."
    )

    assert (
        state.reasoning_output.get(
            "selected_learning_artifact_ids",
            []
        )
        == []
    )


def test_gate_c2_reasoning_non_string_selection_entries_are_ignored():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "Use the learned strategy.",'
            '"selected_learning_artifact_ids": '
            '["artifact:alpha", 123, null, ""]'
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


def test_gate_c2_reasoning_duplicate_selection_ids_are_deduplicated():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "Use the strongest learned strategy.",'
            '"selected_learning_artifact_ids": '
            '["artifact:alpha", "artifact:alpha", "artifact:beta"]'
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
        == [
            "artifact:alpha",
            "artifact:beta",
        ]
    )


def test_gate_c2_reasoning_invalid_json_preserves_raw_reasoning():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    raw_response = (
        "Use the indexed workflow because it is applicable."
    )

    def fake_llm(prompt):
        return raw_response

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["reasoning"]
        == raw_response
    )

    assert (
        state.reasoning_output.get(
            "selected_learning_artifact_ids",
            []
        )
        == []
    )


def test_gate_c2_reasoning_json_with_extra_fields_ignores_unrelated_fields():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "Apply the learned strategy.",'
            '"selected_learning_artifact_ids": ["artifact:alpha"],'
            '"tool": "browser_agent",'
            '"selected_provider": "example"'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["reasoning"]
        == "Apply the learned strategy."
    )

    assert (
        state.reasoning_output[
            "selected_learning_artifact_ids"
        ]
        == ["artifact:alpha"]
    )

    # C-2 concerns learning-artifact selection only.
    assert (
        "tool"
        not in state.reasoning_output
    )


def test_gate_c2_reasoning_selection_field_must_be_explicit():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "artifact:alpha is the best choice."'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        "selected_learning_artifact_ids"
        not in state.reasoning_output
        or state.reasoning_output[
            "selected_learning_artifact_ids"
        ] == []
    )


def test_gate_c2_reasoning_prompt_contract_mentions_structured_selection():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call
    captured = {}

    def fake_llm(prompt):
        captured["prompt"] = prompt

        return (
            '{'
            '"reasoning": "No learned strategy is required.",'
            '"selected_learning_artifact_ids": []'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    prompt = captured["prompt"]

    assert (
        "selected_learning_artifact_ids"
        in prompt
    )

    assert (
        "JSON"
        in prompt
        or "json"
        in prompt
    )


def test_gate_c2_reasoning_existing_state_fields_remain_present():
    pipeline = _pipeline_without_bootstrap()
    state = _state()

    original = cognitive_pipeline_module.safe_llm_call

    def fake_llm(prompt):
        return (
            '{'
            '"reasoning": "The task can use the learned strategy.",'
            '"selected_learning_artifact_ids": ["artifact:alpha"]'
            '}'
        )

    cognitive_pipeline_module.safe_llm_call = fake_llm

    try:
        pipeline._reason(state)
    finally:
        cognitive_pipeline_module.safe_llm_call = original

    assert (
        state.reasoning_output["intent"]
        == "workflow"
    )

    assert (
        state.reasoning_output["goal"]
        == "Complete the workflow."
    )

    assert (
        state.reasoning_output["strategy"]
        == "Use cognitive orchestration pipeline "
        "with retrieved knowledge."
    )

    assert (
        state.reasoning_output["reasoning"]
        == "The task can use the learned strategy."
    )
