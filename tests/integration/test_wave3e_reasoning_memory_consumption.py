import ast
from pathlib import Path

import core.cognition.cognitive_pipeline as cognitive_pipeline


TARGET = (
    Path(__file__).resolve().parents[2]
    / "core"
    / "cognition"
    / "cognitive_pipeline.py"
)

SENTINEL = "WAVE3E-KNOWLEDGE-SENTINEL-7F91"


class FakeState:
    def __init__(self):
        self.user_input = "Explain what Nexora learned."
        self.intent = "research"
        self.goal = "Use previously learned knowledge."
        self.reasoning_output = {
            "memory_context": {
                "relevant_memories": [
                    {
                        "content": SENTINEL,
                        "source": "test-memory",
                    }
                ],
                "knowledge": [
                    {
                        "claim": (
                            "Previously learned knowledge must "
                            "be reusable by reasoning."
                        ),
                        "evidence": SENTINEL,
                    }
                ],
                "relationships": [],
            }
        }
        self.stage = None

    def set_stage(self, value):
        self.stage = value


def test_reasoning_source_contains_canonical_llm_boundary():
    source = TARGET.read_text(
        encoding="utf-8-sig"
    )

    tree = ast.parse(
        source,
        filename=str(TARGET),
    )

    pipeline = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef)
        and node.name == "CognitivePipeline"
    )

    reason = next(
        node
        for node in pipeline.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_reason"
    )

    calls = [
        node
        for node in ast.walk(reason)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "safe_llm_call"
        )
    ]

    assert len(calls) == 1
    assert "memory_context" in ast.unparse(reason)
    assert "Retrieved knowledge and memory context" in ast.unparse(reason)


def test_reasoning_sends_retrieved_knowledge_to_actual_llm_input(monkeypatch):
    captured = {}

    def fake_safe_llm_call(prompt, *args, **kwargs):
        captured["prompt"] = prompt
        return "REASONING-SENTINEL-ACK"

    monkeypatch.setattr(
        cognitive_pipeline,
        "safe_llm_call",
        fake_safe_llm_call,
    )

    state = FakeState()

    pipeline = cognitive_pipeline.CognitivePipeline.__new__(
        cognitive_pipeline.CognitivePipeline
    )

    pipeline._reason(state)

    prompt = captured.get("prompt", "")

    assert SENTINEL in prompt
    assert "Retrieved knowledge and memory context" in prompt
    assert state.reasoning_output["reasoning"] == "REASONING-SENTINEL-ACK"
    assert state.reasoning_output["reasoning_memory_consumed"] is True
    assert state.stage == "reasoning"


def test_reasoning_does_not_perform_hidden_memory_lookup(monkeypatch):
    captured = {}

    def fake_safe_llm_call(prompt, *args, **kwargs):
        captured["prompt"] = prompt
        return "OK"

    monkeypatch.setattr(
        cognitive_pipeline,
        "safe_llm_call",
        fake_safe_llm_call,
    )

    state = FakeState()

    pipeline = cognitive_pipeline.CognitivePipeline.__new__(
        cognitive_pipeline.CognitivePipeline
    )

    pipeline._reason(state)

    assert SENTINEL in captured["prompt"]
    assert state.reasoning_output["reasoning_memory_consumed"] is True
