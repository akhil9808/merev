
# Canonical capability required by this provider.
required_capability = "shell"

import subprocess
import shlex
import os

# Only these commands are allowed
ALLOWED_COMMANDS = {
    "ls",
    "dir",
    "pwd",
    "echo",
    "cat",
    "type",
    "ps",
    "whoami",
    "date",
    "hostname",
    "uname",
    "df",
    "du",
    "free",
    "uptime",
    "env",
}

TIMEOUT_SECONDS = 10


def run(input_data: str) -> dict:
    """
    Execute a whitelisted system command safely.

    Returns:
        {
            "status": "success" | "error",
            "data": "<output>"
        }
    """

    command = str(input_data).strip()

    if not command:
        return {
            "status": "error",
            "data": "Empty command",
        }

    try:
        parts = shlex.split(command, posix=False)
    except ValueError as e:
        return {
            "status": "error",
            "data": f"Invalid command: {e}",
        }

    if not parts:
        return {
            "status": "error",
            "data": "Empty command",
        }

    base = parts[0].lower()

    if base not in ALLOWED_COMMANDS:
        return {
            "status": "error",
            "data": (
                f"Command '{base}' is not whitelisted. "
                f"Allowed: {sorted(ALLOWED_COMMANDS)}"
            ),
        }

    # Windows built-ins
    if os.name == "nt":

        if base == "dir":
            parts = ["cmd", "/c", "dir", *parts[1:]]

        elif base == "echo":
            parts = ["cmd", "/c", "echo", *parts[1:]]

    try:

        result = subprocess.run(
            parts,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            shell=False,
        )

        output = result.stdout.strip()

        if result.returncode != 0:

            error = result.stderr.strip()

            return {
                "status": "error",
                "data": error or f"Exit code {result.returncode}",
            }

        return {
            "status": "success",
            "data": output,
        }

    except subprocess.TimeoutExpired:

        return {
            "status": "error",
            "data": f"Command timed out after {TIMEOUT_SECONDS}s",
        }

    except FileNotFoundError:

        return {
            "status": "error",
            "data": f"Executable '{base}' not found.",
        }

    except Exception as e:

        return {
            "status": "error",
            "data": str(e),
        }