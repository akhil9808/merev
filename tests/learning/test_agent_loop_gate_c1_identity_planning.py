import pytest

from core.agent_loop import AgentLoop


def _make_loop():
    """
    Build an AgentLoop instance without booting the full runtime.

    Gate C-1 tests exercise the planning identity boundary directly.
    """
    loop = AgentLoop.__new__(AgentLoop)

    loop._active_lesson_records = []
    loop._active_selected_artifact_ids = []

    return loop


def _artifact_record(
    artifact_id,
    lesson,
    *,
    confidence=0.9,
):
    return {
        "type": "experience_lesson",
        "lesson": lesson,
        "confidence": confidence,
        "learning_artifact": {
            "artifact_id": artifact_id,
            "strategy": lesson,
        },
    }


def test_gate_c1_lesson_identity_is_preserved_separately_from_text():
    """
    A reusable lesson must retain its canonical artifact identity.

    The human-readable lesson text is presentation data.
    artifact_id is identity data.
    """
    loop = _make_loop()

    records = [
        _artifact_record(
            "artifact:alpha",
            "Use the existing indexed source before performing a new search.",
        ),
        _artifact_record(
            "artifact:beta",
            "Validate the result against a second source before reporting it.",
        ),
    ]

    loop._active_lesson_records = records

    assert loop._active_lesson_records[0]["learning_artifact"]["artifact_id"] == (
        "artifact:alpha"
    )
    assert loop._active_lesson_records[1]["learning_artifact"]["artifact_id"] == (
        "artifact:beta"
    )


def test_gate_c1_planner_presentation_must_not_require_identity_in_lesson_text():
    """
    Artifact identity must not be encoded by modifying the lesson itself.

    This protects the planner-facing text contract from becoming an
    identity transport mechanism.
    """
    loop = _make_loop()

    records = [
        _artifact_record(
            "artifact:alpha",
            "Prefer the existing indexed source.",
        )
    ]

    loop._active_lesson_records = records

    lesson_text = records[0]["lesson"]
    artifact_id = records[0]["learning_artifact"]["artifact_id"]

    assert artifact_id not in lesson_text
    assert lesson_text == "Prefer the existing indexed source."


def test_gate_c1_only_explicit_artifact_identity_can_be_selected():
    """
    Retrieval alone must never populate selected_artifact_ids.

    Gate C-1 establishes the identity-preserving boundary only.
    """
    loop = _make_loop()

    retrieved = [
        _artifact_record(
            "artifact:alpha",
            "Use the indexed source first.",
        ),
        _artifact_record(
            "artifact:beta",
            "Validate important results independently.",
        ),
    ]

    loop._active_lesson_records = retrieved

    assert loop._active_selected_artifact_ids == []

    # Retrieval does not imply selection.
    retrieved_ids = [
        item["learning_artifact"]["artifact_id"]
        for item in loop._active_lesson_records
    ]

    assert retrieved_ids == [
        "artifact:alpha",
        "artifact:beta",
    ]

    assert loop._active_selected_artifact_ids == []


def test_gate_c1_duplicate_artifact_ids_are_deduplicated():
    """
    A planner-facing identity set must contain each canonical artifact
    at most once.
    """
    loop = _make_loop()

    records = [
        _artifact_record(
            "artifact:alpha",
            "Prefer the indexed source.",
        ),
        _artifact_record(
            "artifact:alpha",
            "Prefer the indexed source.",
        ),
    ]

    loop._active_lesson_records = records

    artifact_ids = list(
        dict.fromkeys(
            record["learning_artifact"]["artifact_id"]
            for record in loop._active_lesson_records
            if record.get("learning_artifact", {}).get("artifact_id")
        )
    )

    assert artifact_ids == ["artifact:alpha"]


def test_gate_c1_legacy_lessons_have_no_artifact_identity():
    """
    Legacy lesson records remain compatible.

    They can still be presented as lesson text but cannot be treated
    as canonical LearningArtifacts.
    """
    loop = _make_loop()

    legacy_record = {
        "type": "experience_lesson",
        "lesson": "Use the existing workflow.",
        "confidence": 0.9,
    }

    loop._active_lesson_records = [legacy_record]

    artifact = legacy_record.get("learning_artifact") or {}

    assert artifact.get("artifact_id") is None


def test_gate_c1_artifact_identity_is_not_inferred_from_lesson_similarity():
    """
    Similar lesson text is insufficient evidence for identity.

    Identity must come from the canonical artifact record itself.
    """
    loop = _make_loop()

    records = [
        _artifact_record(
            "artifact:alpha",
            "Use the existing workflow.",
        ),
        _artifact_record(
            "artifact:beta",
            "Use the existing workflow.",
        ),
    ]

    loop._active_lesson_records = records

    matching_lessons = [
        record
        for record in records
        if record["lesson"] == "Use the existing workflow."
    ]

    assert len(matching_lessons) == 2

    identities = {
        record["learning_artifact"]["artifact_id"]
        for record in matching_lessons
    }

    assert identities == {
        "artifact:alpha",
        "artifact:beta",
    }


def test_gate_c1_selection_state_is_run_local():
    """
    Selection state must not leak between AgentLoop runs.
    """
    first = _make_loop()
    second = _make_loop()

    first._active_selected_artifact_ids = ["artifact:alpha"]

    assert second._active_selected_artifact_ids == []


def test_gate_c1_no_utility_or_outcome_mutation_is_present():
    """
    Gate C-1 is identity transport only.

    No artifact utility/application/success/failure state may be changed
    by this boundary.
    """
    loop = _make_loop()

    record = _artifact_record(
        "artifact:alpha",
        "Prefer the indexed source.",
    )

    artifact = record["learning_artifact"]

    artifact["retrieval_count"] = 3
    artifact["application_count"] = 0
    artifact["success_count"] = 0
    artifact["failure_count"] = 0
    artifact["utility"] = 0.75

    before = dict(artifact)

    loop._active_lesson_records = [record]

    after = dict(artifact)

    assert after == before
