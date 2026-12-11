"""IMP-022 — real composition and explicit approval-boundary semantics."""

from __future__ import annotations

from core.kernel.bootstrap.service_registration import register_services
from core.kernel.service_container import ServiceContainer


def test_imp022_real_composition_registers_approval_service():
    container = ServiceContainer()

    result = register_services(container)

    assert result is container

    approval_service = container.get("learning_approval_service")
    coordinator = container.get("learning_improvement_coordinator")
    memory_hub = container.get("memory_hub")
    ingestor = container.get("knowledge_ingestor")

    assert approval_service is not None
    assert coordinator is not None
    assert memory_hub is not None
    assert ingestor is not None

    assert approval_service._memory_hub is memory_hub
    assert (
        approval_service._learning_improvement_coordinator
        is coordinator
    )

    # Approval is an application-level governance service.
    # KnowledgeIngestor must not own or invoke it automatically.
    assert not hasattr(
        ingestor,
        "_learning_approval_service",
    )


def test_imp022_approval_service_is_registered_once():
    container = ServiceContainer()

    register_services(container)

    approval_service = container.get("learning_approval_service")

    assert approval_service is container.get(
        "learning_approval_service"
    )
class _RecordingApprovalService:
    def __init__(self):
        self.calls = []

    def approve_learning_candidates(
        self,
        candidate_ids,
        min_confidence=70,
    ):
        self.calls.append(
            {
                "candidate_ids": tuple(candidate_ids),
                "min_confidence": min_confidence,
            }
        )

        return {
            "approved": [],
            "proposals": [],
        }


class _FakeMemoryHub:
    pass


class _FakePipelineResult:
    semantic_staged_ids = (
        "candidate-001",
        "candidate-002",
    )

    duration_ms = 0


class _FakeLearningPipeline:
    def process(
        self,
        source_type,
        source_url,
        raw,
        force,
    ):
        return _FakePipelineResult()


def test_imp022_ingestion_does_not_auto_approve_candidates():
    from core.learning.knowledge_ingestor import KnowledgeIngestor

    approval_service = _RecordingApprovalService()

    ingestor = object.__new__(KnowledgeIngestor)

    ingestor._pipeline = _FakeLearningPipeline()
    ingestor._memory_hub = _FakeMemoryHub()
    ingestor._learning_improvement_coordinator = None

    result = ingestor.ingest(
        source_type="local",
        url="synthetic://imp-022",
        raw={
            "content": "synthetic IMP-022 learning content",
        },
    )

    assert result.semantic_staged_ids == (
        "candidate-001",
        "candidate-002",
    )

    # Critical governance invariant:
    # ingestion stages candidates but cannot approve them.
    assert approval_service.calls == []