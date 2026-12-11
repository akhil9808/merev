from core.self_improvement.proposal_execution_service import (
    ProposalExecutionService,
)


class FakeProposalStore:
    def __init__(self, proposals=None):
        self.proposals = {
            item["proposal_id"]: dict(item)
            for item in (proposals or [])
        }
        self.approve_calls = []

    def get(self, proposal_id):
        proposal = self.proposals.get(proposal_id)

        if proposal is None:
            return None

        return dict(proposal)

    def approve(
        self,
        proposal_id,
        reason="",
        target_file=None,
        verification_id=None,
    ):
        self.approve_calls.append(
            (
                proposal_id,
                reason,
                target_file,
                verification_id,
            )
        )

        proposal = self.proposals.get(proposal_id)

        if proposal is None:
            return None

        proposal["status"] = "approved"
        proposal["verification_id"] = verification_id

        return dict(proposal)


class FakeBridge:
    def __init__(self):
        self.calls = []

    def execute_proposal(
        self,
        proposal,
        test_command=None,
        reason="",
        benchmark_id="canary-basic-v1",
    ):
        self.calls.append(
            (
                proposal,
                test_command,
                reason,
                benchmark_id,
            )
        )

        return {
            "status": "promoted",
            "allowed": True,
        }


def make_proposal(
    proposal_id="proposal-1",
    status="pending_review",
):
    return {
        "proposal_id": proposal_id,
        "status": status,
        "target_file": (
            "core/self_improvement/"
            "self_upgrade_canary.py"
        ),
        "spec": {
            "improvement": "controlled canary change",
        },
    }


def test_approve_proposal_delegates_to_store_only():
    store = FakeProposalStore(
        [make_proposal()]
    )
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    result = service.approve_proposal(
        "proposal-1",
        reason="explicit review approval",
        target_file=(
            "core/self_improvement/"
            "self_upgrade_canary.py"
        ),
        verification_id="canary-safety-v2",
    )

    assert result["status"] == "approved"
    assert len(store.approve_calls) == 1
    assert bridge.calls == []


def test_approval_never_executes_proposal():
    store = FakeProposalStore(
        [make_proposal()]
    )
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    service.approve_proposal(
        "proposal-1",
        verification_id="canary-safety-v2",
    )

    assert bridge.calls == []


def test_pending_proposal_never_executes():
    store = FakeProposalStore(
        [make_proposal()]
    )
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    result = service.execute_approved_proposal(
        "proposal-1"
    )

    assert result["status"] == "proposal_not_approved"
    assert result["allowed"] is False
    assert bridge.calls == []


def test_missing_proposal_never_executes():
    store = FakeProposalStore([])
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    result = service.execute_approved_proposal(
        "missing-proposal"
    )

    assert result["status"] == "proposal_not_found"
    assert result["allowed"] is False
    assert bridge.calls == []


def test_approved_proposal_delegates_to_existing_bridge():
    store = FakeProposalStore(
        [
            make_proposal(
                status="approved"
            )
        ]
    )
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    result = service.execute_approved_proposal(
        "proposal-1",
        test_command=[
            "python",
            "-m",
            "pytest",
        ],
        reason="explicit execution request",
        benchmark_id="canary-basic-v1",
    )

    assert result["status"] == "promoted"
    assert result["allowed"] is True
    assert len(bridge.calls) == 1

    proposal, command, reason, benchmark = bridge.calls[0]

    assert proposal["proposal_id"] == "proposal-1"
    assert command == [
        "python",
        "-m",
        "pytest",
    ]
    assert reason == "explicit execution request"
    assert benchmark == "canary-basic-v1"


def test_execution_service_does_not_change_pending_state():
    proposal = make_proposal(
        status="pending_review"
    )

    store = FakeProposalStore(
        [proposal]
    )
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    service.execute_approved_proposal(
        "proposal-1"
    )

    assert (
        store.proposals["proposal-1"]["status"]
        == "pending_review"
    )
    assert bridge.calls == []


def test_invalid_proposal_id_is_rejected():
    store = FakeProposalStore()
    bridge = FakeBridge()

    service = ProposalExecutionService(
        proposal_store=store,
        learning_upgrade_bridge=bridge,
    )

    try:
        service.execute_approved_proposal("   ")
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "proposal_id" in str(exc)
