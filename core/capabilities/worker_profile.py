from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass(slots=True)
class WorkerProfile:
    """
    Rich metadata describing a runtime worker.

    This extends the existing metadata already stored by
    WorkerManager without replacing it.
    """

    worker_name: str

    capabilities: List[str] = field(default_factory=list)

    priority: int = 100

    reliability: float = 1.0

    average_latency_ms: float = 0.0

    average_success_rate: float = 1.0

    enabled: bool = True

    metadata: Dict = field(default_factory=dict)

    def has_capability(self, capability: str) -> bool:

        capability = capability.lower()

        return capability in {
            c.lower()
            for c in self.capabilities
        }

    def score(self):

        return (
            self.priority * 0.4
            + self.average_success_rate * 40
            + self.reliability * 20
        )

    def to_dict(self):

        return {
            "worker_name": self.worker_name,
            "capabilities": self.capabilities,
            "priority": self.priority,
            "reliability": self.reliability,
            "average_latency_ms": self.average_latency_ms,
            "average_success_rate": self.average_success_rate,
            "enabled": self.enabled,
            "metadata": self.metadata,
        }