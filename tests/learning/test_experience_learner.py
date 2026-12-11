from core.learning.experience_learner import (
    ExperienceLearner,
)
from core.learning.learning_artifacts import (
    ExperienceRecord,
    OutcomeRecord,
)


def make_experience(
    experience_id,
    *,
    status,
    actions=("inspect", "execute"),
    task_class="data_task",
    goal="Process data",
    failure_reason=None,
):
    return ExperienceRecord(
        experience_id=experience_id,
        task_id=f"task-{experience_id}",
        goal=goal,
        context={
            "task_class": task_class,
            "conditions": [
                "source_available",
            ],
            "applicability": [
                "structured_data",
            ],
        },
        actions=actions,
        tools=("tool.data",),
        outcome=OutcomeRecord(
            outcome_id=f"outcome-{experience_id}",
            status=status,
            goal_satisfied=status == "success",
            failure_reason=failure_reason,
            quality_score=(
                0.9
                if status == "success"
                else 0.2
            ),
            confidence_score=0.9,
        ),
        observations=(
            f"observation-{experience_id}",
        ),
        execution_trace_ids=(
            f"trace-{experience_id}",
        ),
    )


def test_repeated_successes_produce_strategy_candidate():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
        ),
        make_experience(
            "002",
            status="success",
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-001",
    )

    assert artifact is not None
    assert artifact.artifact_type == "strategy"
    assert artifact.status == "candidate"

    assert artifact.strategy == (
        "inspect -> execute"
    )

    assert len(
        artifact.source_experience_ids
    ) == 2

    assert len(
        artifact.evidence_ids
    ) == 2

    assert artifact.utility == 1.0


def test_single_experience_does_not_create_strategy():
    learner = ExperienceLearner()

    artifact = learner.build_candidate(
        [
            make_experience(
                "001",
                status="success",
            ),
        ],
        artifact_id="strategy-002",
    )

    assert artifact is None


def test_same_task_but_different_actions_require_repeated_sequence():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
            actions=("inspect", "execute"),
        ),
        make_experience(
            "002",
            status="success",
            actions=("inspect", "verify"),
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-003",
    )

    assert artifact is None


def test_repeated_sequence_with_failure_retains_failure_evidence():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
        ),
        make_experience(
            "002",
            status="failure",
            failure_reason="tool timeout",
        ),
        make_experience(
            "003",
            status="success",
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-004",
    )

    assert artifact is not None

    assert artifact.utility == (
        2 / 3
    )

    assert artifact.metadata[
        "successful_experiences"
    ] == 2

    assert artifact.metadata[
        "failed_experiences"
    ] == 1

    assert (
        "tool timeout"
        in artifact.failure_warnings
    )


def test_task_class_is_preserved():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
            task_class="research_task",
        ),
        make_experience(
            "002",
            status="success",
            task_class="research_task",
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-005",
    )

    assert artifact is not None
    assert artifact.task_class == (
        "research_task"
    )


def test_applicability_and_conditions_are_preserved():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
        ),
        make_experience(
            "002",
            status="success",
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-006",
    )

    assert artifact is not None

    assert artifact.conditions == (
        "source_available",
    )

    assert artifact.applicability == (
        "structured_data",
    )


def test_candidate_is_never_auto_approved():
    learner = ExperienceLearner()

    artifact = learner.build_candidate(
        [
            make_experience(
                "001",
                status="success",
            ),
            make_experience(
                "002",
                status="success",
            ),
        ],
        artifact_id="strategy-007",
    )

    assert artifact is not None
    assert artifact.status == "candidate"


def test_builder_is_deterministic():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
        ),
        make_experience(
            "002",
            status="success",
        ),
    ]

    first = learner.build_candidate(
        experiences,
        artifact_id="strategy-008",
    )

    second = learner.build_candidate(
        experiences,
        artifact_id="strategy-008",
    )

    assert first is not None
    assert second is not None

    # Learning content must be deterministic.
    # created_at is intentionally generated at construction time.
    assert all(
        getattr(first, field_name) == getattr(second, field_name)
        for field_name in first.__dataclass_fields__
        if field_name != "created_at"
    )

def test_different_task_classes_do_not_get_merged():
    learner = ExperienceLearner()

    experiences = [
        make_experience(
            "001",
            status="success",
            task_class="research_task",
        ),
        make_experience(
            "002",
            status="success",
            task_class="coding_task",
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-009",
    )

    assert artifact is None


def test_no_outcome_evidence_means_no_learning():
    learner = ExperienceLearner()

    experiences = [
        ExperienceRecord(
            experience_id="001",
            task_id="task-001",
            goal="Process data",
            context={
                "task_class": "data_task",
            },
            actions=(
                "inspect",
                "execute",
            ),
            outcome=None,
        ),
        ExperienceRecord(
            experience_id="002",
            task_id="task-002",
            goal="Process data",
            context={
                "task_class": "data_task",
            },
            actions=(
                "inspect",
                "execute",
            ),
            outcome=None,
        ),
    ]

    artifact = learner.build_candidate(
        experiences,
        artifact_id="strategy-010",
    )

    assert artifact is None



