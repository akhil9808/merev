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


from core.runtime.workspace_guard import (
    WorkspaceGuard
)


# =========================================================
# HELPERS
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
        "STARTING WORKSPACE GUARD TEST"
    )

    workspace = os.path.join(
        "workspace",
        "guard_test"
    )

    os.makedirs(
        workspace,
        exist_ok=True
    )

    guard = WorkspaceGuard(
        workspace
    )

    # -----------------------------------------------------
    # SAFE JOIN
    # -----------------------------------------------------

    safe_path = guard.safe_join(
        "data",
        "hello.txt"
    )

    print(
        "SAFE PATH"
    )

    print(safe_path)

    check(
        "Safe path inside workspace",
        guard.is_inside_workspace(
            safe_path
        )
    )

    # -----------------------------------------------------
    # BLOCK ESCAPE
    # -----------------------------------------------------

    blocked = False

    try:

        guard.validate_access(
            "../../Windows/System32"
        )

    except PermissionError:

        blocked = True

    check(
        "Blocked workspace escape",
        blocked
    )

    # -----------------------------------------------------
    # ENSURE DIRECTORY
    # -----------------------------------------------------

    directory = guard.ensure_directory(
        os.path.join(
            workspace,
            "nested",
            "folder"
        )
    )

    check(
        "Directory created",
        os.path.exists(
            directory
        )
    )

    # -----------------------------------------------------
    # FILE WRITE
    # -----------------------------------------------------

    test_file = guard.safe_join(
        "nested",
        "folder",
        "test.txt"
    )

    with open(
        test_file,
        "w",
        encoding="utf-8"
    ) as f:

        f.write(
            "hello nexora"
        )

    check(
        "File created",
        os.path.exists(
            test_file
        )
    )

    # -----------------------------------------------------
    # FILE COUNT
    # -----------------------------------------------------

    count = guard.file_count()

    print(
        "FILE COUNT"
    )

    print(count)

    check(
        "File count >= 1",
        count >= 1
    )

    # -----------------------------------------------------
    # WORKSPACE SIZE
    # -----------------------------------------------------

    size = (
        guard.workspace_size_bytes()
    )

    print(
        "WORKSPACE SIZE"
    )

    print(size)

    check(
        "Workspace size > 0",
        size > 0
    )

    # -----------------------------------------------------
    # CLEANUP
    # -----------------------------------------------------

    shutil.rmtree(
        workspace,
        ignore_errors=True
    )

    print(
        "ALL TESTS PASSED"
    )