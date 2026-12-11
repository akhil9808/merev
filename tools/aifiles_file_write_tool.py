"""
Nexora -> AIFiles file write capability.

The capability is intentionally distinct from shell.
"""

from __future__ import annotations

import json
import os
import subprocess

required_capability = "file_write"

AIFILES_PATH = os.environ.get(
    "NEXORA_AIFILES_PATH",
    r"D:\Projects\Nexora\aifiles",
)

BRIDGE = os.path.join(
    AIFILES_PATH,
    "scripts",
    "nexora-bridge.mjs",
)

def run(command: str) -> str:
    try:
        payload = json.loads(command)
    except json.JSONDecodeError as exc:
        return f"[ERROR] Invalid AIFiles write payload: {exc}"

    if not isinstance(payload, dict):
        return "[ERROR] AIFiles write payload must be an object."

    operation = str(payload.get("operation", "")).strip().lower()
    if operation not in {"create", "write"}:
        return "[ERROR] AIFiles write tool supports only create/write operations."

    payload["operation"] = operation

    try:
        process = subprocess.run(
            [
                "node",
                BRIDGE,
                json.dumps(payload, ensure_ascii=False),
            ],
            cwd=AIFILES_PATH,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return f"[ERROR] AIFiles {operation} operation timed out."
    except OSError as exc:
        return f"[ERROR] Could not launch AIFiles write bridge: {exc}"

    stdout = (process.stdout or "").strip()
    stderr = (process.stderr or "").strip()

    if process.returncode != 0:
        detail = stderr or stdout or "No error details returned."
        return f"[ERROR] AIFiles write bridge exited with code {process.returncode}: {detail}"

    if not stdout:
        if stderr:
            return f"[ERROR] {stderr}"
        return "[ERROR] AIFiles adapter returned no output."

    try:
        result = json.loads(stdout)
    except json.JSONDecodeError:
        return "[ERROR] AIFiles adapter returned malformed JSON."

    if not isinstance(result, dict):
        return "[ERROR] AIFiles adapter response must be a JSON object."

    if result.get("status") != "success":
        return "[ERROR] " + str(result.get("error") or "AIFiles write operation failed.")

    if result.get("verified") is not True:
        return "[ERROR] AIFiles reported an unverified write operation."

    result_path = result.get("path")
    result_bytes = result.get("bytes")
    if not isinstance(result_path, str):
        return "[ERROR] AIFiles write response is missing a valid path."
    if isinstance(result_bytes, bool) or not isinstance(result_bytes, int) or result_bytes < 0:
        return "[ERROR] AIFiles write response is missing a valid byte count."

    return f"File {operation}d and verified: {result_path} (bytes={result_bytes})"
