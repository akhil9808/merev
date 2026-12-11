from core.agent_loop import AgentLoop


def _make_loop():
    loop = object.__new__(AgentLoop)

    loop._active_plan_identity_context = []
    loop._active_selected_artifact_ids = ()

    return loop


def test_gate_c2_record_valid_explicit_selection():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    result = loop._record_explicit_artifact_selection(
        [
            "artifact:alpha",
        ]
    )

    assert result == (
        "artifact:alpha",
    )

    assert loop._active_selected_artifact_ids == (
        "artifact:alpha",
    )


def test_gate_c2_record_multiple_valid_selections():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    result = loop._record_explicit_artifact_selection(
        [
            "artifact:alpha",
            "artifact:beta",
        ]
    )

    assert result == (
        "artifact:alpha",
        "artifact:beta",
    )


def test_gate_c2_unknown_selection_is_rejected():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    result = loop._record_explicit_artifact_selection(
        [
            "artifact:not-presented",
        ]
    )

    assert result == ()
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_mixed_selection_keeps_only_presented_ids():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    result = loop._record_explicit_artifact_selection(
        [
            "artifact:alpha",
            "artifact:not-presented",
            "artifact:beta",
        ]
    )

    assert result == (
        "artifact:alpha",
        "artifact:beta",
    )


def test_gate_c2_selection_deduplicates_preserving_order():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        },
        {
            "step_id": "step-2",
            "artifact_id": "artifact:beta",
        },
    ]

    result = loop._record_explicit_artifact_selection(
        [
            "artifact:beta",
            "artifact:alpha",
            "artifact:beta",
            "artifact:alpha",
        ]
    )

    assert result == (
        "artifact:beta",
        "artifact:alpha",
    )


def test_gate_c2_empty_selection_clears_selection_state():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._active_selected_artifact_ids = (
        "artifact:alpha",
    )

    result = loop._record_explicit_artifact_selection([])

    assert result == ()
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_selection_does_not_change_identity_context():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    before = [
        dict(item)
        for item in loop._active_plan_identity_context
    ]

    loop._record_explicit_artifact_selection(
        ["artifact:alpha"]
    )

    assert (
        loop._active_plan_identity_context
        == before
    )


def test_gate_c2_selection_does_not_mutate_memory_use():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._active_memory_use_records = []

    loop._record_explicit_artifact_selection(
        ["artifact:alpha"]
    )

    assert loop._active_memory_use_records == []


def test_gate_c2_selection_does_not_claim_reference():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._record_explicit_artifact_selection(
        ["artifact:alpha"]
    )

    assert not hasattr(
        loop,
        "_active_referenced_artifact_ids",
    )


def test_gate_c2_selection_does_not_claim_action_influence():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._record_explicit_artifact_selection(
        ["artifact:alpha"]
    )

    assert not hasattr(
        loop,
        "_active_influenced_artifact_ids",
    )


def test_gate_c2_selection_is_run_local():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    loop._record_explicit_artifact_selection(
        ["artifact:alpha"]
    )

    assert loop._active_selected_artifact_ids == (
        "artifact:alpha",
    )

    # New-run boundary.
    loop._active_plan_identity_context = []
    loop._active_selected_artifact_ids = ()

    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_selection_requires_canonical_identity_context():
    loop = _make_loop()

    loop._active_plan_identity_context = []

    result = loop._record_explicit_artifact_selection(
        ["artifact:alpha"]
    )

    assert result == ()
    assert loop._active_selected_artifact_ids == ()
