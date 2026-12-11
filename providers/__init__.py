"""
Canonical Tier 2 provider abstraction package.
"""

from .base_provider import (
    BaseProvider,
    ProviderError,
    ProviderErrorCode,
    normalize_provider_exception,
    provider_error_response,
    CallPayload,
    LivenessReport,
    ProviderConfig,
    ProviderRegistration,
    ProviderResponse,
)

from .ollama_provider import OllamaProvider
from .local_openai_provider import LocalOpenAIProvider

__all__ = [
    "OllamaProvider",
    "LocalOpenAIProvider",
    "BaseProvider",
    "ProviderErrorCode",
    "ProviderError",
    "normalize_provider_exception",
    "provider_error_response",
    "ProviderConfig",
    "ProviderRegistration",
    "CallPayload",
    "ProviderResponse",
    "LivenessReport",
]
