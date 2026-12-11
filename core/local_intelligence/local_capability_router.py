"""
MEREV Local-Only Intelligence Architecture — Capability Router & Model Dispatcher.

Phase 4.5 Deliverable:
Routes tasks to optimal local models based on task capability (reasoning, fast_chat,
coding, general), host hardware capacity, and local model availability.

Enforces:
1. Zero remote/cloud fallback.
2. Local-only destination endpoints.
3. Graceful degradation to deterministic tools and memory when models are offline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any, Dict, List, Optional, Tuple

from config import get_model_name
from core.local_intelligence.hardware_monitor import HardwareMonitor, HardwareMetrics
from core.local_intelligence.local_model_discovery import (
    LocalBackendStatus,
    LocalModelDiscovery,
    LocalModelInfo,
)
from core.local_intelligence.privacy_boundary import (
    validate_local_endpoint,
    ProhibitedRemoteInferenceError,
)


@dataclass(frozen=True)
class LocalRoutingDecision:
    """Decision produced by the capability router for local inference."""
    capability_type: str
    target_backend: str
    target_model: str
    endpoint: str
    can_execute: bool
    fallback_to_deterministic: bool
    keep_alive_setting: str
    hardware_tier: str
    reason: str
    remediation: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability_type": self.capability_type,
            "target_backend": self.target_backend,
            "target_model": self.target_model,
            "endpoint": self.endpoint,
            "can_execute": self.can_execute,
            "fallback_to_deterministic": self.fallback_to_deterministic,
            "keep_alive_setting": self.keep_alive_setting,
            "hardware_tier": self.hardware_tier,
            "reason": self.reason,
            "remediation": self.remediation,
        }


class LocalCapabilityRouter:
    """
    Intelligent router across available local models and inference backends.
    """

    def __init__(
        self,
        hardware_metrics: Optional[HardwareMetrics] = None,
        discovery: Optional[LocalModelDiscovery] = None,
    ) -> None:
        self._hardware = hardware_metrics or HardwareMonitor.probe_hardware()
        self._discovery = discovery or LocalModelDiscovery()

    def determine_keep_alive(self) -> str:
        """
        Determine keep-alive policy based on hardware memory pressure.
        """
        tier = self._hardware.hardware_tier
        if tier == "TIER_1_MICRO":
            return "1m"
        elif tier == "TIER_2_BALANCED":
            return "5m"
        elif tier == "TIER_3_STANDARD":
            return "15m"
        return "30m"

    def route_capability(
        self,
        capability_type: str = "general",
        preferred_model: Optional[str] = None,
    ) -> LocalRoutingDecision:
        """
        Select the best local model for a requested capability.
        Strictly local — never selects or falls back to cloud providers.
        """
        keep_alive = self.determine_keep_alive()
        tier = self._hardware.hardware_tier

        # 1. Discover active local backends
        backends = self._discovery.discover_all_local_backends()
        reachable_backends = [b for b in backends if b.reachable]

        # If no local model server is reachable
        if not reachable_backends:
            configured_default = preferred_model or get_model_name()
            return LocalRoutingDecision(
                capability_type=capability_type,
                target_backend="none",
                target_model=configured_default,
                endpoint="http://127.0.0.1:11434",
                can_execute=False,
                fallback_to_deterministic=True,
                keep_alive_setting=keep_alive,
                hardware_tier=tier,
                reason="No local inference daemon (Ollama or local OpenAI server) is currently reachable.",
                remediation=f"Start local server via 'ollama serve' and pull '{configured_default}'. Deterministic memory, tools, and planning remain active.",
            )

        # 2. Check reachable backends for capability-matching models
        # Prefer primary reachable backend (typically Ollama)
        primary_backend = reachable_backends[0]
        validate_local_endpoint(primary_backend.endpoint)

        installed = primary_backend.installed_models

        # If preferred model explicitly requested and installed
        if preferred_model:
            for m in installed:
                if m.name == preferred_model or m.name.startswith(f"{preferred_model}:"):
                    return LocalRoutingDecision(
                        capability_type=capability_type,
                        target_backend=primary_backend.backend_id,
                        target_model=m.name,
                        endpoint=primary_backend.endpoint,
                        can_execute=True,
                        fallback_to_deterministic=False,
                        keep_alive_setting=keep_alive,
                        hardware_tier=tier,
                        reason=f"Selected explicitly requested local model '{m.name}'.",
                    )

        # 3. Match models by capability
        matching_models: list[LocalModelInfo] = []
        for m in installed:
            if capability_type in m.capabilities:
                matching_models.append(m)

        if matching_models:
            # Pick best match
            selected = matching_models[0]
            return LocalRoutingDecision(
                capability_type=capability_type,
                target_backend=primary_backend.backend_id,
                target_model=selected.name,
                endpoint=primary_backend.endpoint,
                can_execute=True,
                fallback_to_deterministic=False,
                keep_alive_setting=keep_alive,
                hardware_tier=tier,
                reason=f"Selected local model '{selected.name}' matching capability '{capability_type}'.",
            )

        # 4. Fallback to default configured model if installed
        default_name = get_model_name()
        for m in installed:
            if m.name == default_name or m.name.startswith(f"{default_name}:"):
                return LocalRoutingDecision(
                    capability_type=capability_type,
                    target_backend=primary_backend.backend_id,
                    target_model=m.name,
                    endpoint=primary_backend.endpoint,
                    can_execute=True,
                    fallback_to_deterministic=False,
                    keep_alive_setting=keep_alive,
                    hardware_tier=tier,
                    reason=f"Selected default local model '{m.name}'.",
                )

        # 5. Fallback to any installed local model
        if installed:
            fallback_model = installed[0]
            return LocalRoutingDecision(
                capability_type=capability_type,
                target_backend=primary_backend.backend_id,
                target_model=fallback_model.name,
                endpoint=primary_backend.endpoint,
                can_execute=True,
                fallback_to_deterministic=False,
                keep_alive_setting=keep_alive,
                hardware_tier=tier,
                reason=f"Selected available local fallback model '{fallback_model.name}'.",
            )

        # 6. Backend is running, but no models are installed
        return LocalRoutingDecision(
            capability_type=capability_type,
            target_backend=primary_backend.backend_id,
            target_model=default_name,
            endpoint=primary_backend.endpoint,
            can_execute=False,
            fallback_to_deterministic=True,
            keep_alive_setting=keep_alive,
            hardware_tier=tier,
            reason=f"Local backend '{primary_backend.backend_name}' is active, but no models are downloaded.",
            remediation=f"Run 'ollama pull {default_name}' to download the default model. Deterministic systems remain operational.",
        )


__all__ = [
    "LocalRoutingDecision",
    "LocalCapabilityRouter",
]
