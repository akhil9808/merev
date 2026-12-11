"""
Canonical Nexora configuration access surface.

Configuration mechanics are isolated in this module. Runtime and
business-logic modules should consume configuration through the
published accessors rather than reading application environment
variables directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional


DEFAULT_MODEL_NAME = "qwen2.5:3b"
DEFAULT_DATA_DIR = "data"
DEFAULT_SYSTEM_PROMPT_PATH = "prompts/system_prompt.txt"
DEFAULT_MEMORY_FILENAME = "memory.json"
DEFAULT_LOG_FILENAME = "conversation_logs.json"


@dataclass(frozen=True)
class NexoraSettings:
    """
    Immutable canonical application configuration snapshot.
    """

    model_name: str
    data_dir: Path
    system_prompt_path: Path
    memory_path: Path
    log_path: Path
    github_token: Optional[str]


def _read_optional_secret(name: str) -> Optional[str]:
    """
    Read an optional secret from the external runtime environment.

    Empty and whitespace-only values are normalized to None.
    """

    value = os.getenv(name)

    if value is None:
        return None

    value = value.strip()

    return value or None


@lru_cache(maxsize=1)
def get_settings() -> NexoraSettings:
    """
    Return the immutable canonical Nexora configuration snapshot.
    """

    data_dir = Path(
        os.getenv(
            "NEXORA_DATA_DIR",
            DEFAULT_DATA_DIR,
        )
    )

    return NexoraSettings(
        model_name=DEFAULT_MODEL_NAME,
        data_dir=data_dir,
        system_prompt_path=Path(
            DEFAULT_SYSTEM_PROMPT_PATH
        ),
        memory_path=data_dir / DEFAULT_MEMORY_FILENAME,
        log_path=data_dir / DEFAULT_LOG_FILENAME,
        github_token=_read_optional_secret(
            "GITHUB_TOKEN"
        ),
    )


def get_model_name() -> str:
    return get_settings().model_name


def get_data_dir() -> Path:
    return get_settings().data_dir


def get_system_prompt_path() -> Path:
    return get_settings().system_prompt_path


def get_memory_path() -> Path:
    return get_settings().memory_path


def get_log_path() -> Path:
    return get_settings().log_path


def get_github_token() -> Optional[str]:
    return get_settings().github_token
