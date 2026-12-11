"""IMP-022 — explicit learning approval to governed proposal staging."""

from __future__ import annotations

from core.learning.learning_approval_service import LearningApprovalService


class FakeMemoryHub:
    def __init__(self, approved):
        self.approved = approved
        self.calls = []

    def approve_learning_candidates(self, candidate_ids, min_confidence=70):
        self.calls.append(
            {
                "candidate_ids": tuple(candidate_ids),
                "min_confidence": min_confidence,
            }
        )
        return self.approved


class FakeCoordinator:
    def __init__(self, proposals):
        self.proposals = proposals
        self.calls = 0

    def stage_approved_learning_proposals(self):
        self.calls += 1
        return self.proposals


def test_imp022_approved_learning_stages_proposals():
    approved = [
        {
            "candidate_id": "candidate-001",
            "status": "approved",
        }
    ]

    proposals = [
        {
            "proposal_id": "proposal-001",
            "status": "pending_review",
            "source": "approved_experience_lesson",
        }
    ]

    memory_hub = FakeMemoryHub(approved)
    coordinator = FakeCoordinator(proposals)

    service = LearningApprovalService(
        memory_hub=memory_hub,
        learning_improvement_coordinator=coordinator,
    )

    result = service.approve_learning_candidates(
        ["candidate-001"],
        min_confidence=70,
    )

    assert result["approved"] == approved
    assert result["proposals"] == proposals

    assert memory_hub.calls == [
        {
            "candidate_ids": ("candidate-001",),
            "min_confidence": 70,
        }
    ]

    assert coordinator.calls == 1


def test_imp022_no_approval_means_no_proposal_staging():
    memory_hub = FakeMemoryHub([])
    coordinator = FakeCoordinator(
        [
            {
                "proposal_id": "must-not-be-created",
            }
        ]
    )

    service = LearningApprovalService(
        memory_hub=memory_hub,
        learning_improvement_coordinator=coordinator,
    )

    result = service.approve_learning_candidates(
        ["candidate-rejected"],
        min_confidence=70,
    )

    assert result == {
        "approved": [],
        "proposals": [],
    }

    assert coordinator.calls == 0


def test_imp022_service_does_not_execute_upgrade():
    memory_hub = FakeMemoryHub(
        [
            {
                "candidate_id": "candidate-002",
                "status": "approved",
            }
        ]
    )

    coordinator = FakeCoordinator(
        [
            {
                "proposal_id": "proposal-002",
                "status": "pending_review",
            }
        ]
    )

    service = LearningApprovalService(
        memory_hub=memory_hub,
        learning_improvement_coordinator=coordinator,
    )

    result = service.approve_learning_candidates(
        ["candidate-002"],
    )

    assert result["approved"]
    assert result["proposals"]
    assert not hasattr(service, "promote")
    assert not hasattr(service, "execute")
    assert not hasattr(service, "execute_governed_upgrade")
