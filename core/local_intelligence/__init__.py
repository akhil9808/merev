"""
MEREV Local-Only Intelligence Subsystem.

Phase 4.5 Deliverable:
Guarantees 100% local, fully independent AI inference.
Provides hardware-aware model selection, local backend discovery,
capability-based local routing, and strict privacy boundary enforcement.
"""

from .privacy_boundary import (
    ProhibitedRemoteInferenceError,
    PROHIBITED_CLOUD_AI_DOMAINS,
    ALLOWED_LOCAL_HOSTNAMES,
    is_local_ip_address,
    validate_local_endpoint,
    assert_local_inference_only,
)

from .hardware_monitor import (
    HardwareMetrics,
    HardwareMonitor,
)

from .local_model_discovery import (
    LocalModelInfo,
    RunningModelInfo,
    LocalBackendStatus,
    LocalModelDiscovery,
)

from .local_capability_router import (
    LocalRoutingDecision,
    LocalCapabilityRouter,
)

__all__ = [
    # Privacy
    "ProhibitedRemoteInferenceError",
    "PROHIBITED_CLOUD_AI_DOMAINS",
    "ALLOWED_LOCAL_HOSTNAMES",
    "is_local_ip_address",
    "validate_local_endpoint",
    "assert_local_inference_only",
    # Hardware
    "HardwareMetrics",
    "HardwareMonitor",
    # Discovery
    "LocalModelInfo",
    "RunningModelInfo",
    "LocalBackendStatus",
    "LocalModelDiscovery",
    # Router
    "LocalRoutingDecision",
    "LocalCapabilityRouter",
]
