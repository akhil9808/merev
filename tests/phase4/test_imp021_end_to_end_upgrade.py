from core.self_improvement.held_out_benchmark_registry import (
    HeldOutBenchmarkRegistry,
)

from core.self_improvement.self_upgrade_orchestrator import (
    SelfUpgradeOrchestrator,
)

from core.self_improvement.self_improvement_verification_executor import (
    SelfImprovementVerificationExecutor,
)

from core.self_improvement.self_improvement_verification_registry import (
    SelfImprovementVerificationRegistry,
)

from core.self_improvement.trusted_verification_definitions import (
    TRUSTED_VERIFICATION_DEFINITIONS,
)


class FakeController:

    def __init__(
        self,
        generalization=None,
    ):
        self.generalization = (
            generalization
        )
        self.generalization_calls = 0

    def prepare_candidate(
        self,
        proposal,
    ):
        return {
            "candidate_id":
                "candidate-h2",
            "proposal_id":
                proposal["proposal_id"],
            "completion_verification": {
                "verification_id":
                    proposal["verification_id"],
            },
            "target_file":
                "core/self_improvement/self_upgrade_canary.py",
            "status":
                "candidate_ready",
            "patch_code":
                (
                    'def canary_status():\n'
                    '    return "baseline"\n'
                ),
            "promotion": {
                "allowed":
                    False,
            },
        }

    def create_isolated_snapshot(
        self,
        candidate,
    ):
        return "sandbox"

    def evaluate_candidate(
        self,
        candidate,
        test_command,
        workspace,
    ):
        return {
            "candidate_id":
                candidate["candidate_id"],
            "status":
                "candidate_validated",
            "tests": {
                "passed":
                    True,
            },
            "promotion": {
                "allowed":
                    False,
            },
        }

    def evaluate_generalization(
        self,
        candidate,
        benchmark_id,
    ):
        self.generalization_calls += 1

        assert (
            benchmark_id
            == "canary-basic-v1"
        )

        if self.generalization is None:
            return {
                "status":
                    "generalization_evaluated",
                "benchmark_id":
                    benchmark_id,
                "results": [],
            }

        return self.generalization


class DeterministicVerificationExecutor:

    def __init__(self):
        self.verified = {}

    def verify_candidate(
        self,
        proposal,
        workspace,
        execution_id,
    ):
        verification_id = proposal.get(
            "verification_id"
        )

        result = {
            "verification_id":
                verification_id,
            "status":
                "verified",
            "verified":
                True,
            "decision": {
                "allowed":
                    True,
                "reason":
                    "deterministic trusted verification passed",
            },
        }

        self.verified[str(execution_id)] = result
        return result

    def is_verified(
        self,
        candidate_id,
        verification_id,
    ):
        result = self.verified.get(
            str(candidate_id)
        )

        return bool(
            result
            and result.get("verified") is True
            and result.get("verification_id")
                == verification_id
        )


class FakePromotionGate:

    def __init__(self):
        self.requests = []

    def request(
        self,
        candidate,
        reason,
    ):
        self.requests.append(
            candidate
        )

        request = type(
            "Request",
            (),
            {
                "candidate":
                    candidate,
            },
        )

        return request()

    def promote(
        self,
        request,
        authorization,
    ):
        return {
            "status":
                "promoted",
            "promoted":
                True,
        }

    def rollback(
        self,
        request,
    ):
        return {
            "rolled_back":
                True,
        }


class FakePolicy:

    pass


def eligible_proposal():

    return {
        "proposal_id":
            "proposal-h2",
        "verification_id":
            "canary-safety-v2",
        "status":
            "approved",
        "source":
            "approved_experience_lesson",
        "spec": {
            "execution_mode":
                "unsupported",
            "target_file":
                "core/self_improvement/self_upgrade_canary.py",
            "improvement":
                "canary improvement",
        },
        "target_file":
            "core/self_improvement/self_upgrade_canary.py",
        "evidence": {
            "sample_size":
                3,
            "confidence_score":
                95.0,
        },
    }


def passing_generalization():

    benchmark = (
        HeldOutBenchmarkRegistry.get(
            "canary-basic-v1"
        )
    )

    return {
        "status":
            "generalization_evaluated",
        "benchmark_id":
            benchmark.benchmark_id,
        "results": [
            {
                "scenario_id":
                    scenario.scenario_id,
                "baseline_score":
                    0.5,
                "candidate_score":
                    0.6,
                "passed":
                    True,
                "executor":
                    scenario.executor,
            }
            for scenario
            in benchmark.scenarios
        ],
    }


def test_orchestrator_runs_independent_generalization_before_promotion():

    controller = FakeController(
        passing_generalization()
    )

    gate = FakePromotionGate()

    verification_executor = (
        DeterministicVerificationExecutor()
    )
    orchestrator = (
        SelfUpgradeOrchestrator(
            controller,
            gate,
            verification_executor,
        )
    )

    result = (
        orchestrator.execute_governed_upgrade(
            eligible_proposal(),
            [
                "python",
                "-c",
                "print('ok')",
            ],
        )
    )

    assert (
        controller.generalization_calls
        == 1
    )

    assert result[
        "status"
    ] == "promoted"

    assert (
        gate.requests[0][
            "autonomous_upgrade"
        ]
        is True
    )


def test_unknown_benchmark_never_reaches_promotion():

    controller = FakeController(
        passing_generalization()
    )

    gate = FakePromotionGate()

    verification_executor = (
        DeterministicVerificationExecutor()
    )
    orchestrator = (
        SelfUpgradeOrchestrator(
            controller,
            gate,
            verification_executor,
        )
    )

    result = (
        orchestrator.execute_governed_upgrade(
            eligible_proposal(),
            [
                "python",
                "-c",
                "print('ok')",
            ],
            benchmark_id="unknown-benchmark",
        )
    )

    assert (
        result["status"]
        == "generalization_failed"
    )

    assert (
        len(gate.requests)
        == 0
    )


def test_generalization_evidence_is_attached_before_promotion():

    evidence = (
        passing_generalization()
    )

    controller = FakeController(
        evidence
    )

    gate = FakePromotionGate()

    verification_executor = (
        DeterministicVerificationExecutor()
    )
    orchestrator = (
        SelfUpgradeOrchestrator(
            controller,
            gate,
            verification_executor,
        )
    )

    result = (
        orchestrator.execute_governed_upgrade(
            eligible_proposal(),
            [
                "python",
                "-c",
                "print('ok')",
            ],
        )
    )

    assert result[
        "candidate"
    ][
        "generalization"
    ][
        "benchmark_id"
    ] == "canary-basic-v1"

    assert (
        gate.requests[0][
            "generalization"
        ][
            "status"
        ]
        == "generalization_evaluated"
    )


def test_constructor_contract_remains_unchanged():

    controller = FakeController(
        passing_generalization()
    )

    gate = FakePromotionGate()

    verification_executor = (
        DeterministicVerificationExecutor()
    )
    orchestrator = (
        SelfUpgradeOrchestrator(
            controller,
            gate,
            verification_executor,
        )
    )

    assert orchestrator is not None
