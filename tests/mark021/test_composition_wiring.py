from pathlib import Path
import ast


SERVICE_PATH = Path(
    r"core/kernel/bootstrap/service_registration.py"
)


def _read_source() -> str:
    return SERVICE_PATH.read_text(
        encoding="utf-8-sig"
    )


def test_mark021_imports_are_present():
    source = _read_source()

    assert (
        "from core.execution.action_journal import ActionJournal"
        in source
    )
    assert (
        "from core.execution.confirmation_policy import ConfirmationPolicy"
        in source
    )
    assert (
        "from core.execution.compensation_coordinator import CompensationCoordinator"
        in source
    )
    assert (
        "from core.execution.post_compensation_verifier import PostCompensationVerifier"
        in source
    )


def test_mark021_governance_dependencies_are_composed():
    source = _read_source()

    assert "action_journal = (" in source
    assert "confirmation_policy = (" in source
    assert "compensation_coordinator = (" in source
    assert "post_compensation_verifier = (" in source


def test_mark021_tool_executor_receives_shared_governance():
    source = _read_source()

    assert "action_journal=action_journal" in source
    assert "confirmation_policy=confirmation_policy" in source


def test_mark021_services_are_published():
    source = _read_source()

    for service_name in (
        '"action_journal"',
        '"confirmation_policy"',
        '"tool_executor"',
        '"compensation_coordinator"',
        '"post_compensation_verifier"',
    ):
        assert service_name in source


def test_mark021_composition_root_is_valid_python():
    source = _read_source()
    ast.parse(
        source,
        filename=str(SERVICE_PATH),
    )


def test_mark021_tool_executor_has_single_live_construction():
    tree = ast.parse(
        _read_source(),
        filename=str(SERVICE_PATH),
    )

    matches = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        func = node.func

        if (
            isinstance(func, ast.Name)
            and func.id == "ToolExecutor"
        ):
            matches.append(node)

    assert len(matches) == 1


def test_mark021_compensation_coordinator_is_composed_once():
    tree = ast.parse(
        _read_source(),
        filename=str(SERVICE_PATH),
    )

    matches = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        func = node.func

        if (
            isinstance(func, ast.Name)
            and func.id == "CompensationCoordinator"
        ):
            matches.append(node)

    assert len(matches) == 1
