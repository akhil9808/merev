from __future__ import annotations

from typing import Iterable

from core.capabilities.matching.matching_result import MatchingResult
from core.capabilities.models.worker_profile import WorkerProfile


class CapabilityMatcher:
    """
    Finds the most suitable worker for a requested set
    of capabilities.
    """

    def match(
        self,
        required_capabilities: Iterable[str],
        workers: Iterable[WorkerProfile],
    ) -> MatchingResult:

        required = {
            capability.lower().strip()
            for capability in required_capabilities
        }

        best_worker = None
        best_score = -1.0
        best_match = set()

        for worker in workers:

            if not worker.enabled:
                continue

            worker_caps = {
                capability.lower()
                for capability in worker.capabilities
            }

            matched = required & worker_caps

            missing = required - worker_caps

            if not matched:
                continue

            capability_score = (
                len(matched) / len(required)
            ) * 100

            score = (
                capability_score
                + worker.reliability * 20
                + worker.average_success_rate * 20
                - worker.average_latency_ms / 1000
            )

            if score > best_score:

                best_score = score

                best_worker = worker

                best_match = matched

        if best_worker is None:

            return MatchingResult(
                worker_name=None,
                score=0.0,
                matched_capabilities=[],
                missing_capabilities=list(required),
                success=False,
                reason="No worker satisfies requested capabilities.",
            )

        return MatchingResult(
            worker_name=best_worker.worker_name,
            score=best_score,
            matched_capabilities=sorted(best_match),
            missing_capabilities=sorted(
                required - best_match
            ),
            success=True,
        )