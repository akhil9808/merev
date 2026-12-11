"""
Nexora -> AIFiles file read capability.

The capability is intentionally distinct from shell.
"""

from __future__ import annotations

import json
import os
import subprocess

required_capability = "file_read"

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
        return f"[ERROR] Invalid AIFiles read payload: {exc}"

    if not isinstance(payload, dict):
        return "[ERROR] AIFiles read payload must be an object."

    payload["operation"] = "read"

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
        return "[ERROR] AIFiles read operation timed out."
    except OSError as exc:
        return f"[ERROR] Could not launch AIFiles read bridge: {exc}"

    stdout = (process.stdout or "").strip()
    stderr = (process.stderr or "").strip()

    if process.returncode != 0:
        detail = stderr or stdout or "No error details returned."
        return f"[ERROR] AIFiles read bridge exited with code {process.returncode}: {detail}"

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
        return "[ERROR] " + str(result.get("error") or "AIFiles read operation failed.")

    if result.get("verified") is not True:
        return "[ERROR] AIFiles read result was not verified."

    if not isinstance(result.get("path"), str) or not isinstance(result.get("content"), str):
        return "[ERROR] AIFiles read response is missing a valid path or content."

    return (
        f"File read and verified: {result['path']}\n"
        f"--- CONTENT START ---\n"
        f"{result['content']}"
        f"\n--- CONTENT END ---"
    )
