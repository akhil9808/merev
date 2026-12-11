from core.self_improvement.learning_upgrade_bridge import (
    LearningUpgradeBridge,
)


class FakeProposalStore:

    def __init__(
        self,
        proposals,
    ):
        self._proposals = proposals

    def list(self):
        return list(
            self._proposals
        )


class FakeOrchestrator:

    def __init__(
        self,
        eligible=True,
    ):
        self.eligible = eligible
        self.eligibility_calls = []
        self.execution_calls = []

    def autonomous_eligibility(
        self,
        proposal,
    ):
        self.eligibility_calls.append(
            proposal
        )

        return {
            "allowed":
                self.eligible,
            "reason":
                (
                    "eligible"
                    if self.eligible
                    else "denied"
                ),
        }

    def execute_governed_upgrade(
        self,
        proposal,
        test_command,
        reason,
        benchmark_id="canary-basic-v1",
    ):
        self.execution_calls.append(
            (
                proposal,
                test_command,
                reason,
                benchmark_id,
            )
        )

        return {
            "status":
                "promoted",
            "allowed":
                True,
            "promotion": {
                "promoted":
                    True,
            },
            "benchmark_id":
                benchmark_id,
        }


def make_proposal(
    proposal_id,
    status="approved",
):
    return {
        "proposal_id":
            proposal_id,
        "status":
            status,
        "source":
            "approved_experience_lesson",
        "target_file":
            "core/self_improvement/self_upgrade_canary.py",
        "spec": {
            "improvement":
                "controlled canary change",
            "execution_mode":
                "unsupported",
        },
        "evidence": {
            "sample_size":
                4,
            "confidence_score":
                85,
        },
    }


def test_lists_only_approved_proposals():

    store = FakeProposalStore(
        [
            make_proposal(
                "approved-1",
                "approved",
            ),
            make_proposal(
                "pending-1",
                "pending_review",
            ),
        ]
    )

    orchestrator = FakeOrchestrator()

    bridge = LearningUpgradeBridge(
        store,
        orchestrator,
    )

    approved = (
        bridge.list_approved_proposals()
    )

    assert [
        item["proposal_id"]
        for item in approved
    ] == [
        "approved-1"
    ]


def test_unapproved_proposal_never_executes():

    proposal = make_proposal(
        "pending-1",
        "pending_review",
    )

    bridge = LearningUpgradeBridge(
        FakeProposalStore(
            [proposal]
        ),
        FakeOrchestrator(),
    )

    result = bridge.execute_proposal(
        proposal,
        [
            "python",
            "-c",
            "print('blocked')",
        ],
    )

    assert result[
        "status"
    ] == "proposal_not_approved"

    assert result[
        "allowed"
    ] is False


def test_first_eligible_proposal_is_executed():

    proposal = make_proposal(
        "approved-1"
    )

    orchestrator = (
        FakeOrchestrator(
            eligible=True
        )
    )

    bridge = LearningUpgradeBridge(
        FakeProposalStore(
            [proposal]
        ),
        orchestrator,
    )

    result = (
        bridge.execute_first_eligible(
            [
                "python",
                "-c",
                "print('ok')",
            ],
            "bridge test",
        )
    )

    assert result[
        "status"
    ] == "promoted"

    assert result[
        "proposal_id"
    ] == "approved-1"

    assert len(
        orchestrator.execution_calls
    ) == 1


def test_ineligible_proposal_is_skipped():

    proposal = make_proposal(
        "denied-1"
    )

    orchestrator = (
        FakeOrchestrator(
            eligible=False
        )
    )

    bridge = LearningUpgradeBridge(
        FakeProposalStore(
            [proposal]
        ),
        orchestrator,
    )

    result = (
        bridge.execute_first_eligible(
            [
                "python",
                "-c",
                "print('blocked')",
            ]
        )
    )

    assert result[
        "status"
    ] == "no_eligible_proposal"

    assert len(
        orchestrator.execution_calls
    ) == 0


def test_earlier_ineligible_proposal_does_not_block_later_eligible():

    first = make_proposal(
        "denied-1"
    )

    second = make_proposal(
        "approved-2"
    )

    class OrderedOrchestrator(
        FakeOrchestrator
    ):

        def autonomous_eligibility(
            self,
            proposal,
        ):
            self.eligibility_calls.append(
                proposal
            )

            return {
                "allowed":
                    proposal[
                        "proposal_id"
                    ] == "approved-2",
                "reason":
                    "ordered test",
            }

    orchestrator = (
        OrderedOrchestrator()
    )

    bridge = LearningUpgradeBridge(
        FakeProposalStore(
            [first, second]
        ),
        orchestrator,
    )

    result = (
        bridge.execute_first_eligible(
            [
                "python",
                "-c",
                "print('ok')",
            ]
        )
    )

    assert result[
        "proposal_id"
    ] == "approved-2"

    assert len(
        orchestrator.execution_calls
    ) == 1


def test_bridge_does_not_implement_mutation_itself():

    bridge = LearningUpgradeBridge(
        FakeProposalStore([]),
        FakeOrchestrator(),
    )

    assert not hasattr(
        bridge,
        "write_file",
    )

    assert not hasattr(
        bridge,
        "replace_file",
    )

    assert not hasattr(
        bridge,
        "promote_candidate",
    )


def test_empty_store_is_safe():

    bridge = LearningUpgradeBridge(
        FakeProposalStore([]),
        FakeOrchestrator(),
    )

    result = (
        bridge.execute_first_eligible(
            [
                "python",
                "-c",
                "print('none')",
            ]
        )
    )

    assert result[
        "status"
    ] == "no_eligible_proposal"


def test_execute_proposal_passes_reason_through():

    proposal = make_proposal(
        "reason-1"
    )

    orchestrator = FakeOrchestrator()

    bridge = LearningUpgradeBridge(
        FakeProposalStore(
            [proposal]
        ),
        orchestrator,
    )

    bridge.execute_proposal(
        proposal,
        [
            "python",
            "-c",
            "print('ok')",
        ],
        "approved governed route",
    )

    assert (
        orchestrator.execution_calls[0][2]
        == "approved governed route"
    )

def test_execute_proposal_passes_benchmark_id_through():

    proposal = make_proposal(
        "benchmark-1"
    )

    orchestrator = FakeOrchestrator()

    bridge = LearningUpgradeBridge(
        FakeProposalStore(
            [proposal]
        ),
        orchestrator,
    )

    result = bridge.execute_proposal(
        proposal,
        [
            "python",
            "-c",
            "print('ok')",
        ],
        "benchmark propagation",
        benchmark_id="canary-safety-v1",
    )

    assert result[
        "benchmark_id"
    ] == "canary-safety-v1"

    assert (
        orchestrator
        .execution_calls[0][3]
        == "canary-safety-v1"
    )
