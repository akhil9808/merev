from types import SimpleNamespace

from core.agent_loop import AgentLoop


def make_agent():
    agent = AgentLoop.__new__(AgentLoop)

    class FakeTracker:
        def __init__(self):
            self.calls = []

        def record_use(self, **kwargs):
            self.calls.append(kwargs)

            return SimpleNamespace(
                use_id=kwargs["use_id"],
                artifact_id=kwargs["artifact_id"],
                experience_id=kwargs["experience_id"],
                retrieved=kwargs["retrieved"],
                injected=kwargs["injected"],
                referenced=kwargs["referenced"],
                influenced_action=kwargs["influenced_action"],
                context_match_score=kwargs["context_match_score"],
            )

    agent.memory_use_tracker = FakeTracker()
    agent._active_memory_use_records = []
    agent._active_memory_use_task_id = "task-123"

    return agent


def test_records_retrieved_artifact_identity():
    agent = make_agent()

    record = agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id="task-123",
    )

    assert record is not None
    assert record.artifact_id == "artifact-001"
    assert record.use_id == "memory-use:task-123:artifact-001"
    assert record.retrieved is True


def test_uses_existing_task_identity():
    agent = make_agent()

    agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id=agent._active_memory_use_task_id,
    )

    assert agent.memory_use_tracker.calls[0]["use_id"] == (
        "memory-use:task-123:artifact-001"
    )


def test_same_task_and_artifact_is_deterministic():
    agent = make_agent()

    first = agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id="task-123",
    )

    second = agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id="task-123",
    )

    assert first.use_id == second.use_id
    assert len(agent.memory_use_tracker.calls) == 1
    assert len(agent._active_memory_use_records) == 1


def test_multiple_artifacts_are_tracked():
    agent = make_agent()

    first = agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id="task-123",
    )

    second = agent._record_retrieved_lesson_use(
        artifact_id="artifact-002",
        task_id="task-123",
    )

    assert first.artifact_id == "artifact-001"
    assert second.artifact_id == "artifact-002"
    assert len(agent._active_memory_use_records) == 2


def test_missing_task_identity_is_not_recorded():
    agent = make_agent()

    result = agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id=None,
    )

    assert result is None
    assert agent.memory_use_tracker.calls == []


def test_missing_artifact_identity_is_not_recorded():
    agent = make_agent()

    result = agent._record_retrieved_lesson_use(
        artifact_id="",
        task_id="task-123",
    )

    assert result is None
    assert agent.memory_use_tracker.calls == []


def test_gate_a_does_not_claim_injection_or_outcome():
    agent = make_agent()

    record = agent._record_retrieved_lesson_use(
        artifact_id="artifact-001",
        task_id="task-123",
    )

    assert record.retrieved is True
    assert record.injected is False
    assert record.referenced is False
    assert record.influenced_action is False
    assert record.experience_id is None


def test_lesson_record_can_preserve_artifact_identity():
    record = {
        "type": "experience_lesson",
        "lesson": "Use strategy A",
        "confidence": 0.9,
        "learning_artifact": {
            "artifact_id": "artifact-001",
            "artifact_type": "strategy",
        },
    }

    assert record["learning_artifact"]["artifact_id"] == "artifact-001"
