import pytest

from core.execution.compensation_contract import (
    CONTRACT_VERSION,
    CompensationContract,
)


def test_non_reversible_contract():
    contract = CompensationContract.non_reversible(
        action_id="action:001",
        reason="Cannot be reversed.",
    )

    assert contract.action_id == "action:001"
    assert contract.reversible is False
    assert contract.mode == "none"
    assert contract.has_compensation is False
    assert contract.can_auto_compensate is False


def test_automatic_contract():
    contract = CompensationContract.automatic(
        action_id="action:002",
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        compensation_inputs={
            "path": "C:/temp/example.txt",
            "backup_id": "backup-123",
        },
        description="Restore original contents.",
    )

    assert contract.reversible is True
    assert contract.mode == "automatic"
    assert contract.has_compensation is True
    assert contract.can_auto_compensate is True
    assert contract.compensation_capability_type == "file_write"
    assert contract.compensation_tool_name == "restore_file"
    assert contract.compensation_inputs["backup_id"] == "backup-123"


def test_manual_contract():
    contract = CompensationContract.manual(
        action_id="action:003",
        description="Ask the operator to reverse the external change.",
    )

    assert contract.reversible is True
    assert contract.mode == "manual"
    assert contract.has_compensation is True
    assert contract.can_auto_compensate is False


def test_automatic_requires_capability():
    with pytest.raises(ValueError, match="capability"):
        CompensationContract.automatic(
            action_id="action:004",
            compensation_capability_type="",
            compensation_tool_name="restore_file",
        )


def test_automatic_requires_tool():
    with pytest.raises(ValueError, match="tool"):
        CompensationContract.automatic(
            action_id="action:005",
            compensation_capability_type="file_write",
            compensation_tool_name="",
        )


def test_reversible_none_invalid():
    with pytest.raises(ValueError, match="automatic or manual"):
        CompensationContract(
            action_id="action:006",
            reversible=True,
            mode="none",
        )


def test_non_reversible_automatic_invalid():
    with pytest.raises(ValueError, match="mode='none'"):
        CompensationContract(
            action_id="action:007",
            reversible=False,
            mode="automatic",
            compensation_capability_type="file_write",
            compensation_tool_name="restore_file",
        )


def test_non_reversible_capability_invalid():
    with pytest.raises(ValueError, match="compensation capability"):
        CompensationContract(
            action_id="action:008",
            reversible=False,
            mode="none",
            compensation_capability_type="file_write",
        )


def test_manual_requires_description():
    with pytest.raises(ValueError, match="description"):
        CompensationContract.manual(
            action_id="action:009",
            description="",
        )


def test_immutable():
    contract = CompensationContract.non_reversible(
        action_id="action:010",
    )

    with pytest.raises(AttributeError):
        contract.action_id = "changed"


def test_inputs_are_snapshot():
    inputs = {
        "path": "C:/temp/example.txt",
    }

    contract = CompensationContract.automatic(
        action_id="action:011",
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        compensation_inputs=inputs,
    )

    inputs["path"] = "C:/changed.txt"

    assert contract.compensation_inputs["path"] == "C:/temp/example.txt"


def test_serialization():
    contract = CompensationContract.automatic(
        action_id="action:012",
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        compensation_inputs={"backup_id": "b-1"},
    )

    payload = contract.as_dict()

    assert payload["action_id"] == "action:012"
    assert payload["reversible"] is True
    assert payload["mode"] == "automatic"
    assert payload["compensation_inputs"] == {"backup_id": "b-1"}
    assert payload["contract_version"] == CONTRACT_VERSION


def test_confirmation_defaults_true():
    contract = CompensationContract.automatic(
        action_id="action:013",
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
    )

    assert contract.requires_human_confirmation is True


def test_confirmation_metadata_can_be_false():
    contract = CompensationContract.automatic(
        action_id="action:014",
        compensation_capability_type="file_write",
        compensation_tool_name="restore_file",
        confirmation_required=False,
    )

    assert contract.requires_human_confirmation is False


def test_invalid_mode():
    with pytest.raises(ValueError, match="Invalid compensation mode"):
        CompensationContract(
            action_id="action:015",
            reversible=False,
            mode="execute",
        )


def test_empty_action_id():
    with pytest.raises(ValueError, match="action_id"):
        CompensationContract.non_reversible(
            action_id="",
        )