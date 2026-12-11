import os
import shutil
import sys


sys.path.insert(
    0,
    os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            ".."
        )
    )
)


from core.runtime.filesystem_guard import (
    FilesystemGuard
)

from core.runtime.permission_manager import (
    PermissionManager
)

from core.runtime.runtime_policy import (
    SAFE_READONLY_POLICY,
    STANDARD_AGENT_POLICY,
)

from core.runtime.workspace_guard import (
    WorkspaceGuard
)


# =========================================================
# HELPER
# =========================================================

def check(
    label,
    condition,
):

    status = (
        "PASS"
        if condition
        else "FAIL"
    )

    print(
        f"[{status}] {label}"
    )

    if not condition:

        raise AssertionError(
            label
        )


# =========================================================
# TEST
# =========================================================

if __name__ == "__main__":

    print(
        "STARTING PERMISSION MANAGER TEST"
    )

    workspace = os.path.join(
        "workspace",
        "permission_test"
    )

    os.makedirs(
        workspace,
        exist_ok=True
    )

    workspace_guard = WorkspaceGuard(
        workspace
    )

    filesystem_guard = (
        FilesystemGuard()
    )

    manager = PermissionManager(
        workspace_guard,
        filesystem_guard,
    )

    # -----------------------------------------------------
    # ALLOWED WRITE
    # -----------------------------------------------------

    safe_file = os.path.join(
        workspace,
        "notes.txt"
    )

    validated = manager.validate_write(
        STANDARD_AGENT_POLICY,
        safe_file,
    )

    print(
        "VALIDATED WRITE"
    )

    print(validated)

    check(
        "Write allowed",
        validated.endswith(
            "notes.txt"
        )
    )

    # -----------------------------------------------------
    # BLOCKED DELETE
    # -----------------------------------------------------

    delete_blocked = False

    try:

        manager.validate_delete(
            STANDARD_AGENT_POLICY,
            safe_file,
        )

    except PermissionError:

        delete_blocked = True

    check(
        "Delete blocked by policy",
        delete_blocked
    )

    # -----------------------------------------------------
    # BLOCKED NETWORK
    # -----------------------------------------------------

    network_blocked = False

    try:

        manager.validate_network(
            SAFE_READONLY_POLICY
        )

    except PermissionError:

        network_blocked = True

    check(
        "Network blocked",
        network_blocked
    )

    # -----------------------------------------------------
    # BLOCKED SHELL
    # -----------------------------------------------------

    shell_blocked = False

    try:

        manager.validate_shell(
            SAFE_READONLY_POLICY
        )

    except PermissionError:

        shell_blocked = True

    check(
        "Shell blocked",
        shell_blocked
    )

    # -----------------------------------------------------
    # BLOCK PROTECTED FILE
    # -----------------------------------------------------

    protected_blocked = False

    try:

        manager.validate_write(
            STANDARD_AGENT_POLICY,
            os.path.join(
                workspace,
                ".env"
            )
        )

    except PermissionError:

        protected_blocked = True

    check(
        "Protected file blocked",
        protected_blocked
    )

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    summary = manager.summarize_policy(
        STANDARD_AGENT_POLICY
    )

    print(
        "POLICY SUMMARY"
    )

    print(summary)

    check(
        "Summary contains policy_name",
        "policy_name"
        in summary
    )

    shutil.rmtree(
        workspace,
        ignore_errors=True
    )

    print(
        "ALL TESTS PASSED"
    )