from __future__ import annotations

from core.capabilities.discovery.worker_discovery import WorkerDiscovery
from core.capabilities.services.capability_service import CapabilityService
from core.runtime.worker_manager import WorkerManager


class CapabilityRegistry:
    """
    Compatibility façade.

    Provides capability-based worker lookup while using
    WorkerManager as the underlying source of truth.
    """

    def __init__(
        self,
        worker_manager: WorkerManager,
    ):

        self.worker_manager = worker_manager

        self.discovery = WorkerDiscovery(
            worker_manager
        )

        self.service = CapabilityService(
            self.discovery
        )

    def find_worker(
        self,
        *capabilities: str,
    ):

        return self.service.find_best_worker(
            capabilities
        )