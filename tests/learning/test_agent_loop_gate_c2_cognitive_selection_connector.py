from core.agent_loop import AgentLoop


def _make_loop():
    loop = object.__new__(AgentLoop)

    loop._active_plan_identity_context = []
    loop._active_selected_artifact_ids = ()

    return loop


def test_gate_c2_cognitive_connector_accepts_explicit_selected_ids():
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

    reasoning_output = {
        "reasoning": "The first learned strategy is applicable.",
        "selected_learning_artifact_ids": [
            "artifact:alpha",
        ],
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == (
        "artifact:alpha",
    )

    assert loop._active_selected_artifact_ids == (
        "artifact:alpha",
    )


def test_gate_c2_cognitive_connector_accepts_multiple_explicit_ids():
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

    reasoning_output = {
        "selected_learning_artifact_ids": [
            "artifact:alpha",
            "artifact:beta",
        ],
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == (
        "artifact:alpha",
        "artifact:beta",
    )


def test_gate_c2_cognitive_connector_rejects_unpresented_ids():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "selected_learning_artifact_ids": [
            "artifact:not-presented",
        ],
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == ()
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_cognitive_connector_filters_mixed_ids():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "selected_learning_artifact_ids": [
            "artifact:alpha",
            "artifact:not-presented",
        ],
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == (
        "artifact:alpha",
    )


def test_gate_c2_cognitive_connector_requires_mapping():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    assert (
        loop._record_cognitive_artifact_selection(None)
        == ()
    )

    assert (
        loop._record_cognitive_artifact_selection(
            "artifact:alpha"
        )
        == ()
    )

    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_cognitive_connector_missing_field_means_no_selection():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "reasoning": "Use the available learned approach."
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == ()
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_cognitive_connector_does_not_parse_reasoning_text():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "reasoning": (
            "I recommend artifact:alpha because it appears "
            "appropriate for this task."
        )
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == ()
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_cognitive_connector_does_not_infer_from_identity_context():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "reasoning": "Use the relevant retrieved experience."
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == ()
    assert loop._active_selected_artifact_ids == ()


def test_gate_c2_cognitive_connector_deduplicates_ids():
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

    reasoning_output = {
        "selected_learning_artifact_ids": [
            "artifact:alpha",
            "artifact:alpha",
            "artifact:beta",
        ]
    }

    result = loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert result == (
        "artifact:alpha",
        "artifact:beta",
    )


def test_gate_c2_cognitive_connector_does_not_mark_reference():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "selected_learning_artifact_ids": [
            "artifact:alpha",
        ]
    }

    loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert not hasattr(
        loop,
        "_active_referenced_artifact_ids",
    )


def test_gate_c2_cognitive_connector_does_not_mark_influence():
    loop = _make_loop()

    loop._active_plan_identity_context = [
        {
            "step_id": "step-1",
            "artifact_id": "artifact:alpha",
        }
    ]

    reasoning_output = {
        "selected_learning_artifact_ids": [
            "artifact:alpha",
        ]
    }

    loop._record_cognitive_artifact_selection(
        reasoning_output
    )

    assert not hasattr(
        loop,
        "_active_influenced_artifact_ids",
    )


def test_gate_c2_cognitive_connector_preserves_identity_context():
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

    loop._record_cognitive_artifact_selection(
        {
            "selected_learning_artifact_ids": [
                "artifact:alpha",
            ]
        }
    )

    assert (
        loop._active_plan_identity_context
        == before
    )
