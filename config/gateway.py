"""
Canonical configuration gateway.

Provides a single public access point to the active
ConfigurationSystem instance.
"""

from __future__ import annotations

from typing import Optional

from config.manager import ConfigurationSystem

# ---------------------------------------------------------
# Singleton instance
# ---------------------------------------------------------

_config: Optional[ConfigurationSystem] = None

class _ConfigNamespace:
    def __init__(self, manager, prefix: str):
        self._manager = manager
        self._prefix = prefix

    def __getattr__(self, name):
        key = f"{self._prefix}.{name}"

        try:
            value = self._manager.get_value(f"nexora.{key}")
        except Exception:
            try:
                value = self._manager.get_value(key)
            except Exception:
                try:
                    value = self._manager.get_sub_config(f"nexora.{key}")
                except Exception:
                    try:
                        value = self._manager.get_sub_config(key)
                    except Exception as exc:
                        raise AttributeError(key) from exc

        if isinstance(value, dict):
            return _ConfigNamespace(
                self._manager,
                key,
            )

        return value


class _LegacyConfigAdapter:
    def __init__(self, manager):
        self._manager = manager

    def __getattr__(self, name):
        return _ConfigNamespace(
            self._manager,
            name,
        )

def get_config(
    key: str | None = None,
    default=None,
):
    """
    Backward-compatible configuration accessor.

    Usage:

        get_config()
            -> returns ConfigurationSystem

        get_config("memory.text_embedding_model")
            -> returns configuration value

        get_config("memory.text_embedding_model", "default")
            -> returns value or supplied default
    """

    global _config

    if _config is None:
    	_config = ConfigurationSystem()

    	_config.load_configuration(
        	profile="local",
        	overrides={},
    	)

    if key is None:
        return _LegacyConfigAdapter(_config)

    try:
        return _config.get_value(f"nexora.{key}")
    except Exception:
        try:
            return _config.get_value(key)
        except Exception:
            return default


def reload_config() -> ConfigurationSystem:
    """
    Reload configuration from disk.
    """

    cfg = get_config()
    cfg.reload()

    return cfg


def reset_config_for_tests() -> None:
    """
    Reset the singleton.

    Used only by tests.
    """

    global _config
    _config = None