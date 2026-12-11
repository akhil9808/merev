"""
Canonical prompt access boundary for Nexora.

Prompt consumers should obtain prompt content through this package rather
than opening prompt files directly or duplicating prompt text in runtime
modules.
"""

from prompts.loader import (
    PromptLoadError,
    clear_prompt_cache,
    load_system_prompt,
)

__all__ = (
    "PromptLoadError",
    "clear_prompt_cache",
    "load_system_prompt",
)