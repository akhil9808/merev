"""
Canonical runtime binding boundary for IMP-011.

This module sits above the Tier 2 provider abstraction. It owns concrete
provider construction and runtime selection without putting orchestration,
planning, or routing logic inside provider implementations.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from providers import (
    BaseProvider,
    ProviderConfig,
    ProviderRegistration,
)

from core.kernel.discovery.provider_discovery import ProviderDiscovery
from core.kernel.discovery.provider_discovery import ProviderSelectionMetrics
from core.capabilities.registry import CapabilityRegistry, CapabilitySchema
from config.platform_environment import get_ollama_api_base


ProviderFactory = Callable[[], BaseProvider]


class ProviderRuntimeRegistry:
    """
    Runtime provider binding and late-selection boundary.

    Provider metadata remains declarative in CapabilityRegistry.
    Concrete provider construction happens here.
    """

    def __init__(
        self,
        *,
        discovery: ProviderDiscovery | None = None,
        capability_registry: CapabilityRegistry | None = None,
    ) -> None:
        self._discovery = discovery or ProviderDiscovery()
        self._capability_registry = (
            capability_registry
            if capability_registry is not None
            else CapabilityRegistry()
        )
        self._factories: dict[str, ProviderFactory] = {}
        self._configs: dict[str, ProviderConfig] = {}
        self._registrations: dict[str, ProviderRegistration] = {}
        self._metrics: dict[str, ProviderSelectionMetrics] = {}

    def register(
        self,
        *,
        registration: ProviderRegistration,
        factory: ProviderFactory,
        config: ProviderConfig,
        metrics: ProviderSelectionMetrics | None = None,
    ) -> None:
        if not isinstance(registration, ProviderRegistration):
            raise TypeError(
                "registration must be a ProviderRegistration instance"
            )

        if not callable(factory):
            raise TypeError("factory must be callable")

        if not isinstance(config, ProviderConfig):
            raise TypeError(
                "config must be a ProviderConfig instance"
            )

        provider_id = registration.provider_id

        self._registrations[provider_id] = registration
        self._factories[provider_id] = factory
        self._configs[provider_id] = config

        if metrics is not None:
            if not isinstance(
                metrics,
                ProviderSelectionMetrics,
            ):
                raise TypeError(
                    "metrics must be a ProviderSelectionMetrics instance"
                )
            self._metrics[provider_id] = metrics

    def resolve(
        self,
        provider_id: str,
    ) -> BaseProvider:
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError(
                "provider_id must be a non-empty string"
            )

        provider_id = provider_id.strip()

        factory = self._factories.get(provider_id)
        config = self._configs.get(provider_id)

        if factory is None or config is None:
            raise LookupError(
                f"No runtime provider registered: {provider_id}"
            )

        provider = factory()

        if not isinstance(provider, BaseProvider):
            raise TypeError(
                f"Provider factory for {provider_id!r} "
                "did not return a BaseProvider"
            )

        configured = provider.configure(config)

        if configured is not True:
            raise RuntimeError(
                f"Provider configuration failed: {provider_id}"
            )

        return provider

    def select_capability(
        self,
        capability_type: str,
    ) -> BaseProvider:
        if not isinstance(capability_type, str) or not capability_type.strip():
            raise ValueError(
                "capability_type must be a non-empty string"
            )

        selected = self._discovery.select_capability(
            self._capability_registry,
            capability_type.strip(),
            dict(self._metrics),
        )

        if selected is None:
            if self._registrations:
                return self.select_provider()
            raise LookupError(
                f"No provider available for capability: {capability_type}"
            )

        return self.resolve(selected.registration.provider_id)

    def select_provider(self) -> BaseProvider:
        """
        Select the highest-ranked currently registered provider.

        Selection happens at call time so the concrete provider remains
        replaceable without modifying callers.
        """

        registrations = tuple(
            sorted(
                self._registrations.values(),
                key=lambda registration: registration.provider_id,
            )
        )

        if not registrations:
            raise LookupError("No runtime providers are registered")

        metrics = dict(self._metrics)

        selected = self._discovery.select(
            registrations,
            metrics,
        )

        if selected is None:
            raise LookupError(
                "No provider has usable runtime selection metrics"
            )

        return self.resolve(
            selected.registration.provider_id
        )

    def get_registered_provider_ids(self) -> tuple[str, ...]:
        return tuple(
            sorted(self._registrations)
        )


def build_default_provider_runtime_registry(
    *,
    provider_factory: ProviderFactory | None = None,
    capability_registry: CapabilityRegistry | None = None,
) -> ProviderRuntimeRegistry:
    """
    Build the canonical application provider runtime registry.

    The concrete provider import is intentionally isolated to this
    composition/binding boundary rather than the LLM caller.
    """

    import os

    from providers import OllamaProvider

    factory = (
        provider_factory
        if provider_factory is not None
        else OllamaProvider
    )


    capability_registry = (
        capability_registry
        if capability_registry is not None
        else CapabilityRegistry()
    )

    registration = ProviderRegistration(
        provider_id=OllamaProvider.PROVIDER_ID,
        supported_models=(),
        latency_bounds_ms={
            "max": 2000,
        },
        parameter_schemas={
            "chat": {
                "model": "str",
                "messages": "list",
            },
        },
    )

    capability_registry.register_capability(
        CapabilitySchema(
            capability_type="LLMChat",
            input_schema={
                "type": "object",
                "properties": {
                    "model": {"type": "string"},
                    "messages": {"type": "array"},
                },
                "required": ["model", "messages"],
                "additionalProperties": False,
            },
            output_schema={
                "type": "object",
                "properties": {
                    "content": {"type": "string"},
                },
                "required": ["content"],
                "additionalProperties": False,
            },
        )
    )

    if not capability_registry.has_provider(
        OllamaProvider.PROVIDER_ID
    ):
        capability_registry.register_provider(registration)

    capability_registry.register_tool(
        tool_id="ollama_llm_chat",
        capability_type="LLMChat",
        provider_id=OllamaProvider.PROVIDER_ID,
        health_status="healthy",
        reliability=1.0,
        cost_coefficient=0.0,
    )

    registry = ProviderRuntimeRegistry(
        capability_registry=capability_registry,
    )

    registry.register(
        registration=registration,
        factory=factory,
        config=ProviderConfig(
            provider_id=OllamaProvider.PROVIDER_ID,
            settings={
                "host": (
                    get_ollama_api_base().strip()
                    or "http://127.0.0.1:11434"
                ),
                "timeout": 120.0,
            },
        ),
        metrics=ProviderSelectionMetrics(
            cost=0.0,
            success_rate=1.0,
            latency_ms=1.0,
        ),
    )

    return registry


__all__ = [
    "ProviderFactory",
    "ProviderRuntimeRegistry",
    "build_default_provider_runtime_registry",
]
