"""
Canonical Nexora configuration package.
"""

from config.settings import (
    NexoraSettings,
    get_data_dir,
    get_github_token,
    get_log_path,
    get_memory_path,
    get_model_name,
    get_settings,
    get_system_prompt_path,
)

from config.gateway import (
    get_config,
    reload_config,
    reset_config_for_tests,
)

__all__ = [
    "NexoraSettings",
    "get_settings",
    "get_config",
    "reload_config",
    "reset_config_for_tests",
    "get_model_name",
    "get_data_dir",
    "get_system_prompt_path",
    "get_memory_path",
    "get_log_path",
    "get_github_token",
]
