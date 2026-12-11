"""
Legacy Nexora configuration compatibility surface.

Canonical configuration ownership now belongs to the top-level
``config`` package. This module preserves the historical constants
for existing consumers while delegating their values to the
canonical configuration boundary.

New code should import from ``config`` instead of ``core.config``.
"""

from config import (
    get_log_path,
    get_memory_path,
    get_model_name,
    get_system_prompt_path,
)


MODEL_NAME = get_model_name()

SYSTEM_PROMPT_PATH = get_system_prompt_path().as_posix()

MEMORY_PATH = get_memory_path().as_posix()

LOG_PATH = get_log_path().as_posix()


__all__ = [
    "MODEL_NAME",
    "SYSTEM_PROMPT_PATH",
    "MEMORY_PATH",
    "LOG_PATH",
]
