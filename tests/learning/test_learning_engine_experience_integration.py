from core.learning_engine import LearningEngine
from core.learning.learning_artifacts import ExperienceRecord, OutcomeRecord


def make_experience(
    experience_id,
    *,
    status="success",
    failure_reason=None,
):
    outcome = OutcomeRecord(
        outcome_id=f"outcome-{experience_id}",
        status=status,
        goal_satisfied=(status == "success"),
        failure_reason=failure_reason,
    )

    return ExperienceRecord(
        experience_id=experience_id,
        task_id=f"task-{experience_id}",
        goal="process structured request",
        context={
            "task_class": "structured_processing",
            "conditions": ("source_available",),
            "applicability": ("structured_data",),
        },
        actions=(
            "retrieve_source",
            "validate_data",
            "process_request",
        ),
        tools=("test_tool",),
        outcome=outcome,
    )


def test_learning_engine_delegates_experience_learning():
    engine = LearningEngine()

    experiences = [
        make_experience("001"),
        make_experience("002"),
    ]

    artifact = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-001",
    )

    assert artifact is not None
    assert artifact.artifact_id == "strategy-engine-001"
    assert artifact.artifact_type == "strategy"
    assert artifact.status == "candidate"
    assert artifact.task_class == "structured_processing"
    assert artifact.utility == 1.0


def test_learning_engine_returns_none_without_repeated_evidence():
    engine = LearningEngine()

    experiences = [
        make_experience("001"),
    ]

    artifact = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-002",
    )

    assert artifact is None


def test_learning_engine_does_not_require_memory_hub_for_candidate_generation():
    engine = LearningEngine(memory_hub=None)

    experiences = [
        make_experience("001"),
        make_experience("002"),
    ]

    artifact = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-003",
    )

    assert artifact is not None
    assert artifact.status == "candidate"


def test_learning_engine_does_not_persist_or_approve_candidate():
    class MemoryHubProbe:
        def __init__(self):
            self.calls = []

        def stage_learning(self, *args, **kwargs):
            self.calls.append(("stage_learning", args, kwargs))

        def approve_learning(self, *args, **kwargs):
            self.calls.append(("approve_learning", args, kwargs))

    memory_hub = MemoryHubProbe()
    engine = LearningEngine(memory_hub=memory_hub)

    experiences = [
        make_experience("001"),
        make_experience("002"),
    ]

    artifact = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-004",
    )

    assert artifact is not None
    assert artifact.status == "candidate"
    assert memory_hub.calls == []


def test_learning_engine_preserves_failure_evidence():
    engine = LearningEngine()

    experiences = [
        make_experience("001"),
        make_experience(
            "002",
            status="failure",
            failure_reason="tool timeout",
        ),
        make_experience("003"),
    ]

    artifact = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-005",
    )

    assert artifact is not None
    assert artifact.utility == 2 / 3
    assert artifact.failure_warnings == ("tool timeout",)


def test_learning_engine_candidate_generation_is_deterministic():
    engine = LearningEngine()

    experiences = [
        make_experience("001"),
        make_experience("002"),
    ]

    first = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-006",
    )

    second = engine.learn_from_experiences(
        experiences,
        artifact_id="strategy-engine-006",
    )

    assert first is not None
    assert second is not None

    assert all(
        getattr(first, field_name) == getattr(second, field_name)
        for field_name in first.__dataclass_fields__
        if field_name != "created_at"
    )
