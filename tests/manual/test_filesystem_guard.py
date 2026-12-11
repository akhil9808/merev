import os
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
# TESTS
# =========================================================

if __name__ == "__main__":

    print(
        "STARTING FILESYSTEM GUARD TEST"
    )

    guard = FilesystemGuard()

    # -----------------------------------------------------
    # SAFE FILE
    # -----------------------------------------------------

    safe = guard.validate_write(
        "hello.txt"
    )

    check(
        "Safe write allowed",
        safe is True
    )

    # -----------------------------------------------------
    # BLOCK EXECUTABLE
    # -----------------------------------------------------

    blocked_exe = False

    try:

        guard.validate_write(
            "virus.exe"
        )

    except PermissionError:

        blocked_exe = True

    check(
        "Executable blocked",
        blocked_exe
    )

    # -----------------------------------------------------
    # BLOCK PROTECTED FILE
    # -----------------------------------------------------

    blocked_env = False

    try:

        guard.validate_write(
            ".env"
        )

    except PermissionError:

        blocked_env = True

    check(
        "Protected file blocked",
        blocked_env
    )

    # -----------------------------------------------------
    # ALLOWED TEXT FILE
    # -----------------------------------------------------

    allowed = guard.is_allowed_text_file(
        "main.py"
    )

    check(
        "Python file allowed",
        allowed
    )

    # -----------------------------------------------------
    # FILTER SAFE FILES
    # -----------------------------------------------------

    files = [

        "main.py",
        "notes.txt",
        "virus.exe",
        ".env",
        "script.js",

    ]

    safe_files = (
        guard.filter_safe_files(
            files
        )
    )

    print(
        "SAFE FILES"
    )

    print(safe_files)

    check(
        "Safe file filtering works",
        "virus.exe"
        not in safe_files
    )

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    summary = guard.summary()

    print(
        "SUMMARY"
    )

    print(summary)

    check(
        "Summary contains blocked_extensions",
        "blocked_extensions"
        in summary
    )

    print(
        "ALL TESTS PASSED"
    )