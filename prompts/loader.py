"""
Canonical prompt loader for Nexora.

Responsibilities
----------------
- Resolve the configured system prompt through canonical configuration.
- Load prompt content using explicit UTF-8 decoding.
- Reject missing, non-file, unreadable, or empty prompt sources.
- Cache successfully loaded prompt content for stable runtime access.
- Provide an explicit cache reset hook for tests and controlled reloads.

This module owns prompt file loading. Runtime consumers should depend on
load_system_prompt() rather than opening configured prompt files directly.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from config import get_system_prompt_path


class PromptLoadError(RuntimeError):
    """Raised when a configured prompt cannot be loaded safely."""


def _resolve_prompt_path(path: Path) -> Path:
    """
    Resolve a configured prompt path.

    Relative paths remain relative to the current process working directory,
    preserving the existing Nexora configuration contract.
    """
    return path.expanduser()


def _read_prompt(path: Path) -> str:
    """
    Read and validate prompt content from *path*.
    """
    resolved = _resolve_prompt_path(path)

    if not resolved.exists():
        raise PromptLoadError(
            f"Configured system prompt does not exist: {resolved}"
        )

    if not resolved.is_file():
        raise PromptLoadError(
            f"Configured system prompt is not a file: {resolved}"
        )

    try:
        content = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise PromptLoadError(
            f"Unable to read configured system prompt: {resolved}"
        ) from exc

    if not content.strip():
        raise PromptLoadError(
            f"Configured system prompt is empty: {resolved}"
        )

    return content


@lru_cache(maxsize=1)
def load_system_prompt() -> str:
    """
    Return the canonical Nexora system prompt.

    The configured path comes exclusively from the canonical configuration
    layer. Successfully loaded content is cached for the process lifetime
    unless clear_prompt_cache() is called explicitly.
    """
    return _read_prompt(get_system_prompt_path())


def clear_prompt_cache() -> None:
    """
    Clear cached prompt content.

    Intended for controlled reloads and isolated tests.
    """
    load_system_prompt.cache_clear()