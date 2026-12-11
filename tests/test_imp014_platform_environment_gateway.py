"""IMP-014 Step 2F2 platform environment gateway acceptance tests."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from config.platform_environment import (
    get_process_path,
    get_windows_local_app_data,
    get_windows_roaming_app_data,
)


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core"
GATEWAY = ROOT / "config" / "platform_environment.py"
SAFE_TOOL_PIPELINE = CORE / "safe_tool_pipeline.py"
BROWSER_CONNECTOR = CORE / "connectors" / "browser_connector.py"
GITHUB_CONNECTOR = CORE / "connectors" / "github_connector.py"


def _python_files(root: Path):
    return sorted(
        path
        for path in root.rglob("*.py")
        if "__pycache__" not in path.parts
    )


def _direct_environment_reads(path: Path):
    tree = ast.parse(
        path.read_text(encoding="utf-8-sig"),
        filename=str(path),
    )

    findings = []

    for node in ast.walk(tree):

        if not isinstance(node, ast.Call):
            continue

        func = node.func

        if (
            isinstance(func, ast.Attribute)
            and func.attr == "getenv"
            and isinstance(func.value, ast.Name)
            and func.value.id == "os"
        ):
            findings.append(
                (node.lineno, "os.getenv")
            )
            continue

        if not (
            isinstance(func, ast.Attribute)
            and func.attr == "get"
        ):
            continue

        value = func.value

        if not (
            isinstance(value, ast.Attribute)
            and value.attr == "environ"
            and isinstance(value.value, ast.Name)
            and value.value.id == "os"
        ):
            continue

        findings.append(
            (node.lineno, "os.environ.get")
        )

    return findings


def test_platform_environment_gateway_exists():
    assert GATEWAY.is_file()


def test_process_path_reads_host_environment(monkeypatch):
    monkeypatch.setenv(
        "PATH",
        "imp014-test-path",
    )

    assert (
        get_process_path()
        == "imp014-test-path"
    )


def test_process_path_preserves_historical_fallback(monkeypatch):
    monkeypatch.delenv(
        "PATH",
        raising=False,
    )

    assert (
        get_process_path()
        == "/usr/bin:/bin"
    )


def test_process_path_accepts_explicit_fallback(monkeypatch):
    monkeypatch.delenv(
        "PATH",
        raising=False,
    )

    assert (
        get_process_path("custom-fallback")
        == "custom-fallback"
    )


def test_windows_local_app_data_reads_host_environment(
    monkeypatch,
):
    monkeypatch.setenv(
        "LOCALAPPDATA",
        r"C:\Imp014\Local",
    )

    assert (
        get_windows_local_app_data()
        == r"C:\Imp014\Local"
    )


def test_windows_local_app_data_defaults_to_empty(
    monkeypatch,
):
    monkeypatch.delenv(
        "LOCALAPPDATA",
        raising=False,
    )

    assert (
        get_windows_local_app_data()
        == ""
    )


def test_windows_roaming_app_data_reads_host_environment(
    monkeypatch,
):
    monkeypatch.setenv(
        "APPDATA",
        r"C:\Imp014\Roaming",
    )

    assert (
        get_windows_roaming_app_data()
        == r"C:\Imp014\Roaming"
    )


def test_windows_roaming_app_data_defaults_to_empty(
    monkeypatch,
):
    monkeypatch.delenv(
        "APPDATA",
        raising=False,
    )

    assert (
        get_windows_roaming_app_data()
        == ""
    )


def test_core_contains_no_direct_os_environment_reads():
    findings = []

    for path in _python_files(CORE):

        for line, kind in _direct_environment_reads(path):

            findings.append(
                (
                    str(path.relative_to(ROOT)),
                    line,
                    kind,
                )
            )

    assert findings == []


def test_safe_tool_pipeline_uses_platform_gateway():
    source = SAFE_TOOL_PIPELINE.read_text(
        encoding="utf-8-sig"
    )

    assert (
        "from config.platform_environment "
        "import get_process_path"
        in source
    )

    assert (
        '"PATH": get_process_path()'
        in source
    )

    assert (
        'os.environ.get("PATH"'
        not in source
    )


def test_browser_connector_uses_platform_gateway():
    source = BROWSER_CONNECTOR.read_text(
        encoding="utf-8-sig"
    )

    assert (
        "get_windows_local_app_data"
        in source
    )

    assert (
        "get_windows_roaming_app_data"
        in source
    )

    assert (
        'os.environ.get("LOCALAPPDATA"'
        not in source
    )

    assert (
        'os.environ.get("APPDATA"'
        not in source
    )


def test_platform_values_are_not_profile_configuration():
    profile_root = (
        ROOT
        / "config"
        / "profiles"
    )

    forbidden = (
        "LOCALAPPDATA",
        "APPDATA",
    )

    for path in sorted(
        profile_root.glob("*.yaml")
    ):

        source = path.read_text(
            encoding="utf-8-sig"
        )

        for token in forbidden:
            assert token not in source


def test_github_secret_boundary_is_preserved():
    source = GITHUB_CONNECTOR.read_text(
        encoding="utf-8-sig"
    )

    assert (
        "_DEFAULT_TOKEN = "
        "(get_github_token() or \"\")"
        in source
    )


def test_config_package_does_not_import_core():
    config_root = ROOT / "config"

    violations = []

    for path in _python_files(config_root):

        tree = ast.parse(
            path.read_text(
                encoding="utf-8-sig"
            ),
            filename=str(path),
        )

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    if (
                        alias.name.split(".")[0]
                        == "core"
                    ):

                        violations.append(
                            (
                                path,
                                node.lineno,
                                alias.name,
                            )
                        )

            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.split(".")[0]
                == "core"
            ):

                violations.append(
                    (
                        path,
                        node.lineno,
                        node.module,
                    )
                )

    assert violations == []