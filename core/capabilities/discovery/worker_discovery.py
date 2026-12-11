from __future__ import annotations

from typing import List

from core.capabilities.models.worker_profile import WorkerProfile
from core.runtime.worker_manager import WorkerManager


class WorkerDiscovery:

    def __init__(
        self,
        worker_manager: WorkerManager,
    ):

        self.worker_manager = worker_manager

    def discover(self) -> List[WorkerProfile]:

        profiles = []

        for info in self.worker_manager.list_worker_info():

            metadata = info.get("metadata", {})

            profiles.append(
                WorkerProfile(
                    worker_name=info["worker_name"],
                    capabilities=metadata.get(
                        "capabilities",
                        [],
                    ),
                    priority=metadata.get(
                        "priority",
                        100,
                    ),
                    reliability=metadata.get(
                        "reliability",
                        1.0,
                    ),
                    average_latency_ms=metadata.get(
                        "average_latency_ms",
                        0.0,
                    ),
                    average_success_rate=metadata.get(
                        "average_success_rate",
                        1.0,
                    ),
                    enabled=metadata.get(
                        "enabled",
                        True,
                    ),
                    metadata=metadata,
                )
            )

        return profiles