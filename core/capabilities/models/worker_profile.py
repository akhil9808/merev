from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class WorkerProfile:
    """
    Represents a worker and its capabilities.
    """

    worker_name: str

    capabilities: list[str] = field(default_factory=list)

    priority: int = 100

    reliability: float = 1.0

    average_latency_ms: float = 0.0

    average_success_rate: float = 1.0

    enabled: bool = True

    metadata: dict[str, Any] = field(default_factory=dict)

    def has_capability(self, capability: str) -> bool:
        return capability.lower() in (
            c.lower() for c in self.capabilities
        )

    def score(self) -> float:
        if not self.enabled:
            return 0.0

        latency_penalty = self.average_latency_ms / 1000.0

        return (
            self.reliability
            * self.average_success_rate
            * (1 / (1 + latency_penalty))
        )

    def to_dict(self) -> dict:
        return {
            "worker_name": self.worker_name,
            "capabilities": list(self.capabilities),
            "priority": self.priority,
            "reliability": self.reliability,
            "average_latency_ms": self.average_latency_ms,
            "average_success_rate": self.average_success_rate,
            "enabled": self.enabled,
            "metadata": dict(self.metadata),
        }