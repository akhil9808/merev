from core.episodic.experience_learning_synthesizer import (
    ExperienceLearningSynthesizer,
)


def make_experiences():
    return [
        {
            "experience_id": "e1",
            "capability": "research",
            "tool_id": "browser_agent",
            "concepts": ["memory"],
            "experience_status": "completed",
        },
        {
            "experience_id": "e2",
            "capability": "research",
            "tool_id": "browser_agent",
            "concepts": ["memory"],
            "experience_status": "completed",
        },
        {
            "experience_id": "e3",
            "capability": "research",
            "tool_id": "browser_agent",
            "concepts": ["memory"],
            "experience_status": "completed",
        },
        {
            "experience_id": "e4",
            "capability": "research",
            "tool_id": "browser_agent",
            "concepts": ["memory"],
            "experience_status": "failed",
        },
        {
            "experience_id": "e5",
            "capability": "research",
            "tool_id": "other_tool",
            "concepts": ["memory"],
            "experience_status": "failed",
        },
        {
            "experience_id": "e6",
            "capability": "tool_execute",
            "tool_id": "calculator",
            "concepts": ["calculator"],
            "experience_status": "completed",
        },
    ]


def test_synthesizes_evidence_backed_candidate():
    synthesizer = (
        ExperienceLearningSynthesizer(
            min_samples=3
        )
    )

    candidate = synthesizer.synthesize(
        make_experiences(),
        capability="research",
    )

    assert candidate is not None
    assert candidate["kind"] == (
        "experience_lesson"
    )
    assert candidate["status"] == (
        "candidate"
    )
    assert candidate["sample_size"] == 5
    assert candidate["success_count"] == 3
    assert candidate["failure_count"] == 2
    assert candidate["success_rate"] == 0.6
    assert candidate["confidence"] == 0.6


def test_supporting_experience_ids_are_explicit():
    synthesizer = (
        ExperienceLearningSynthesizer()
    )

    candidate = synthesizer.synthesize(
        make_experiences(),
        capability="research",
    )

    assert set(
        candidate[
            "supporting_experience_ids"
        ]
    ) == {
        "e1",
        "e2",
        "e3",
        "e4",
        "e5",
    }


def test_candidate_id_is_deterministic():
    synthesizer = (
        ExperienceLearningSynthesizer()
    )

    first = synthesizer.synthesize(
        make_experiences(),
        capability="research",
    )

    second = synthesizer.synthesize(
        list(
            reversed(
                make_experiences()
            )
        ),
        capability="research",
    )

    assert first["candidate_id"] == (
        second["candidate_id"]
    )


def test_tool_filter_changes_evidence_set():
    synthesizer = (
        ExperienceLearningSynthesizer(
            min_samples=2
        )
    )

    candidate = synthesizer.synthesize(
        make_experiences(),
        tool_id="browser_agent",
    )

    assert candidate["sample_size"] == 4
    assert candidate["success_count"] == 3
    assert candidate["failure_count"] == 1
    assert candidate["success_rate"] == 0.75


def test_concept_filter_uses_observed_experiences():
    synthesizer = (
        ExperienceLearningSynthesizer()
    )

    candidate = synthesizer.synthesize(
        make_experiences(),
        concept="memory",
    )

    assert candidate is not None
    assert candidate["sample_size"] == 5


def test_insufficient_sample_returns_none():
    synthesizer = (
        ExperienceLearningSynthesizer(
            min_samples=3
        )
    )

    candidate = synthesizer.synthesize(
        [
            {
                "experience_id": "e1",
                "experience_status": "completed",
            },
            {
                "experience_id": "e2",
                "experience_status": "failed",
            },
        ]
    )

    assert candidate is None


def test_unobserved_status_is_not_counted():
    synthesizer = (
        ExperienceLearningSynthesizer(
            min_samples=2
        )
    )

    candidate = synthesizer.synthesize(
        [
            {
                "experience_id": "e1",
                "experience_status": "completed",
            },
            {
                "experience_id": "e2",
                "experience_status": "created",
            },
            {
                "experience_id": "e3",
                "experience_status": "failed",
            },
        ]
    )

    assert candidate["sample_size"] == 2
    assert candidate["success_count"] == 1
    assert candidate["failure_count"] == 1
    assert candidate["success_rate"] == 0.5


def test_no_llm_or_planner_dependency():
    synthesizer = (
        ExperienceLearningSynthesizer()
    )

    assert synthesizer.synthesize(
        make_experiences(),
        capability="research",
    )["status"] == "candidate"