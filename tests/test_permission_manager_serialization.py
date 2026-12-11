from core.runtime.permission_manager import AgentPermissions


def test_allow_tool_execute_serialization_round_trip():
    original = AgentPermissions(
        agent_name="serialization_test",
        allow_tool_execute=True,
    )

    payload = original.to_dict()

    assert "allow_tool_execute" in payload
    assert payload["allow_tool_execute"] is True

    restored = AgentPermissions.from_dict(payload)

    assert restored.allow_tool_execute is True


def test_allow_tool_execute_false_round_trip():
    original = AgentPermissions(
        agent_name="serialization_false_test",
        allow_tool_execute=False,
    )

    payload = original.to_dict()

    assert payload["allow_tool_execute"] is False

    restored = AgentPermissions.from_dict(payload)

    assert restored.allow_tool_execute is False


def test_allow_tool_execute_missing_field_defaults_to_false():
    restored = AgentPermissions.from_dict(
        {
            "agent_name": "legacy_permission"
        }
    )

    assert restored.allow_tool_execute is False
