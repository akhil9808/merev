"""
Platform environment gateway.

This module centralizes access to operating-system environment values that
describe the host process or user platform.

These values are intentionally separate from the canonical ConfigurationSystem:

* PATH is inherited process execution context.
* LOCALAPPDATA is a Windows platform/user-directory value.
* APPDATA is a Windows platform/user-directory value.

They are not Nexora profile configuration and must not be persisted in YAML
configuration profiles.

Core runtime modules must use this gateway instead of reading os.environ or
os.getenv directly.
"""

from __future__ import annotations

import os


def get_process_path(
    default: str = "/usr/bin:/bin",
) -> str:
    """
    Return the host process PATH.

    The fallback preserves the historical sandbox behavior used by
    SafeToolPipeline when PATH is unavailable.
    """

    return os.environ.get(
        "PATH",
        default,
    )


def get_windows_local_app_data() -> str:
    """
    Return the Windows LOCALAPPDATA directory, if available.
    """

    return os.environ.get(
        "LOCALAPPDATA",
        "",
    )


def get_ollama_api_base() -> str:
    """
    Return the Ollama API base URL, if configured.
    """

    return os.environ.get(
        "OLLAMA_API_BASE",
        "",
    )


def get_windows_roaming_app_data() -> str:
    """
    Return the Windows APPDATA directory, if available.
    """

    return os.environ.get(
        "APPDATA",
        "",
    )


__all__ = [
    "get_process_path",
    "get_windows_local_app_data",
    "get_windows_roaming_app_data",
]