from __future__ import annotations

from typing import Iterable

from core.capabilities.discovery.worker_discovery import WorkerDiscovery
from core.capabilities.matching.capability_matcher import CapabilityMatcher


class CapabilityService:

    def __init__(
        self,
        discovery: WorkerDiscovery,
    ):

        self.discovery = discovery

        self.matcher = CapabilityMatcher()

    def find_best_worker(
        self,
        required_capabilities: Iterable[str],
    ):

        workers = self.discovery.discover()

        return self.matcher.match(
            required_capabilities,
            workers,
        )