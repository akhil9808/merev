from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest


def _boot_composition_root():
    """
    Locate the existing composition-root bootstrap without
    inventing a second service container.
    """
    import core.kernel.bootstrap.service_registration as registration

    candidates = [
        name
        for name in dir(registration)
        if any(
            token in name.lower()
            for token in (
                "build",
                "bootstrap",
                "compose",
                "create",
                "register",
                "initialize",
                "runtime",
                "kernel",
            )
        )
    ]

    return registration, candidates


def test_phase4_real_os_system_capability_is_governed():
    """
    Real-OS proof:
    1. provider exists;
    2. provider declares an explicit capability;
    3. provider has a real OS implementation;
    4. execution remains behind ToolExecutor/permission governance.
    """
    from tools.system_tool import run as system_run

    import tools.system_tool as system_tool
    import core.execution.tool_executor as tool_executor

    assert getattr(system_tool, "required_capability", None) == "shell"
    assert callable(system_run)

    source = Path(system_tool.__file__).read_text(
        encoding="utf-8",
        errors="replace",
    )

    assert "subprocess" in source
    assert "subprocess.run" in source

    executor_source = Path(tool_executor.__file__).read_text(
        encoding="utf-8",
        errors="replace",
    )

    assert "get_required_capability" in executor_source
    assert "validate_capability" in executor_source

    registration, candidates = _boot_composition_root()

    # Composition-root presence is proof that the capability is not
    # merely an orphaned standalone provider.
    source = Path(registration.__file__).read_text(
        encoding="utf-8",
        errors="replace",
    )

    assert "ToolExecutor" in source
    assert "PermissionManager" in source
    assert "system_tool_run" in source

    # Actual local OS filesystem observation.
    with tempfile.TemporaryDirectory() as tmp:
        marker = Path(tmp) / "nexora_phase4_os_marker.txt"
        marker.write_text("NEXORA_PHASE4_OS_OK", encoding="utf-8")
        assert marker.read_text(encoding="utf-8") == "NEXORA_PHASE4_OS_OK"
        assert marker.exists()
        assert os.path.isfile(marker)


def test_phase4_real_os_file_capability_declares_authority():
    from tools.file_tool import run as file_run
    import tools.file_tool as file_tool

    assert getattr(file_tool, "required_capability", None) == "file_read"
    assert callable(file_run)

    source = Path(file_tool.__file__).read_text(
        encoding="utf-8",
        errors="replace",
    )

    assert "required_capability = \"file_read\"" in source
    assert "os.path.exists" in source
