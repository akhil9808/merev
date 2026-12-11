import core.agent_loop as agent_loop_module
from core.agent_loop import AgentLoop


class ExplodingMemoryHub:
    def __init__(self):
        self.retrieve_calls = 0

    def retrieve(self, prompt):
        self.retrieve_calls += 1
        raise AssertionError(
            "Implicit MemoryHub.retrieve() was called."
        )


def test_llm_does_not_implicitly_retrieve_memory(monkeypatch):
    memory = ExplodingMemoryHub()

    loop = object.__new__(AgentLoop)
    loop.memory_hub = memory

    captured = {}

    def fake_safe_llm_call(prompt, default=""):
        captured["prompt"] = prompt
        return "isolated response"

    monkeypatch.setattr(
        agent_loop_module,
        "safe_llm_call",
        fake_safe_llm_call,
    )

    result = loop._llm(
        "Execute the current step."
    )

    assert result == "isolated response"
    assert memory.retrieve_calls == 0
    assert captured["prompt"] == (
        "Execute the current step."
    )


def test_llm_accepts_explicit_memory_only(monkeypatch):
    loop = object.__new__(AgentLoop)

    captured = {}

    def fake_safe_llm_call(prompt, default=""):
        captured["prompt"] = prompt
        return "ok"

    monkeypatch.setattr(
        agent_loop_module,
        "safe_llm_call",
        fake_safe_llm_call,
    )

    result = loop._llm(
        "Answer current request.",
        memory_context=(
            "Preferred response style: concise"
        ),
    )

    assert result == "ok"
    assert (
        "Explicit memory context:"
        in captured["prompt"]
    )
    assert (
        "Preferred response style: concise"
        in captured["prompt"]
    )


def test_isolated_context_contains_only_declared_dependencies():
    loop = object.__new__(AgentLoop)

    context = loop._build_isolated_step_context(
        {
            "step-1": {
                "step_id": "step-1",
                "capability": "file_write",
                "success": True,
                "output": (
                    r"D:\Projects\Nexora\nexora_demo.txt"
                ),
            }
        }
    )

    assert "step-1" in context
    assert "file_write" in context
    assert "nexora_demo.txt" in context


def test_unrelated_context_is_not_present():
    loop = object.__new__(AgentLoop)

    context = loop._build_isolated_step_context(
        {
            "step-1": {
                "step_id": "step-1",
                "capability": "file_write",
                "success": True,
                "output": "expected file",
            }
        }
    )

    assert "UNRELATED INDUSTRIAL MEMORY" not in context


def test_failed_dependency_is_not_exposed():
    loop = object.__new__(AgentLoop)

    context = loop._build_isolated_step_context(
        {
            "step-1": {
                "step_id": "step-1",
                "capability": "file_write",
                "success": False,
                "output": "failure output",
            }
        }
    )

    assert context == ""


def test_empty_dependencies_produce_empty_context():
    loop = object.__new__(AgentLoop)

    assert (
        loop._build_isolated_step_context({})
        == ""
    )

    assert (
        loop._build_isolated_step_context(None)
        == ""
    )
