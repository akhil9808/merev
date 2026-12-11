"""Compatibility facade for legacy Nexora AIFiles callers.

The historical implementation launched the AIFiles CLI directly and returned
terminal text, without a structured preview/approval contract. Keep the public
provider ID for compatibility, but route it through the dedicated validated
organization provider instead of launching an unrestricted CLI subprocess.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

# Keep the permission distinct from general shell access. The delegated provider
# applies the same allowed-root, preview/approval, and postcondition checks as the
# new aifiles_organize capability.
required_capability = "aifiles_cli"
_PROVIDER_MODULE: ModuleType | None = None


def _load_organization_provider() -> ModuleType:
    global _PROVIDER_MODULE
    if _PROVIDER_MODULE is not None:
        return _PROVIDER_MODULE

    provider_path = Path(__file__).with_name("aifiles_organize_tool.py")
    if not provider_path.is_file():
        raise FileNotFoundError(
            f"Structured AIFiles organization provider is missing: {provider_path}"
        )
    spec = importlib.util.spec_from_file_location(
        "_nexora_aifiles_organize_provider", provider_path
    )
    if spec is None or spec.loader is None:
        raise ImportError("Could not load structured AIFiles organization provider.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _PROVIDER_MODULE = module
    return module


def run(command: str) -> dict[str, Any]:
    """Delegate to the governed organization provider; never launch a raw CLI."""
    try:
        provider = _load_organization_provider()
        return provider.run(command)
    except Exception as exc:
        return {
            "status": "error",
            "data": "[ERROR] Legacy AIFiles entry point delegated safely but failed: "
            f"{type(exc).__name__}: {exc}",
        }
