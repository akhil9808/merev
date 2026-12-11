import json

from core.agent_loop import AgentLoop


def test_exact_content_preserves_single_period():
    loop = object.__new__(AgentLoop)

    step = (
        "Create file nexora_multistep.txt "
        "with exact content: "
        "Nexora multi-step prototype proof."
    )

    payload = loop._extract_exact_file_write_input(
        step
    )

    assert payload is not None

    data = json.loads(payload)

    assert data["operation"] == "create"
    assert data["path"] == "nexora_multistep.txt"
    assert data["content"] == (
        "Nexora multi-step prototype proof."
    )
    assert data["content"].endswith(".")
    assert not data["content"].endswith("..")


def test_exact_content_preserves_intentional_double_period():
    loop = object.__new__(AgentLoop)

    step = (
        "Create file example.txt "
        "with exact content: "
        "Text that intentionally ends.."
    )

    payload = loop._extract_exact_file_write_input(
        step
    )

    assert payload is not None

    data = json.loads(payload)

    assert data["content"] == (
        "Text that intentionally ends.."
    )


def test_exact_content_preserves_punctuation():
    loop = object.__new__(AgentLoop)

    step = (
        "Create file punctuation.txt "
        "with exactly this content: "
        "Hello: world! Version 1.2. [OK]."
    )

    payload = loop._extract_exact_file_write_input(
        step
    )

    data = json.loads(payload)

    assert data["content"] == (
        "Hello: world! Version 1.2. [OK]."
    )


def test_exact_content_preserves_embedded_colons():
    loop = object.__new__(AgentLoop)

    step = (
        "Create file colon.txt "
        "with exact content: "
        "Time: 10:30:00"
    )

    payload = loop._extract_exact_file_write_input(
        step
    )

    data = json.loads(payload)

    assert data["content"] == (
        "Time: 10:30:00"
    )


def test_non_exact_file_request_returns_none():
    loop = object.__new__(AgentLoop)

    step = (
        "Create file example.txt "
        "with content hello"
    )

    assert (
        loop._extract_exact_file_write_input(
            step
        )
        is None
    )


def test_exact_content_does_not_use_llm():
    loop = object.__new__(AgentLoop)

    called = {
        "value": False,
    }

    def forbidden_llm(*args, **kwargs):
        called["value"] = True
        raise AssertionError(
            "Exact-content parsing must be deterministic."
        )

    loop._llm = forbidden_llm

    payload = loop._extract_exact_file_write_input(
        "Create file test.txt "
        "with exact content: Hello."
    )

    assert payload is not None
    assert called["value"] is False
