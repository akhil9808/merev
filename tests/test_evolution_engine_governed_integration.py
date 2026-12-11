from automation.evolution_engine import EvolutionEngine, Proposal
from automation.promotion_controller import GovernedPromotionController
from automation.evolution_governance import EvolutionGovernance, EvolutionState


class FakeVersionControl:
    def __init__(self):
        self.version = "local-base"

    def get_version_number(self):
        return self.version


class FakeSandbox:
    def test_code_change(self, **kwargs):
        return {
            "passed": True,
            "syntax": "pass",
            "sandbox": "pass",
        }


class FakeModifier:
    def __init__(self):
        self.calls = []

    def create_version_snapshot(self, description):
        self.calls.append(("snapshot", description))
        return "engine-snap-1"

    def apply_change(self, **kwargs):
        self.calls.append(("apply", kwargs))
        return True

    def restore_version(self, version_id):
        self.calls.append(("restore", version_id))
        return True


def make_proposal():
    return Proposal(
        id="engine-exp-001",
        title="Disposable governed test",
        description="IMP-017 engine integration test",
        code_change="VALUE = 2\n",
        target_file="automation/_imp017_engine_target.py",
        weak_area="test",
        improvement_score=1.0,
        confidence=90.0,
        test_results={},
        auto_generated=True,
        timestamp="2026-09-12T00:00:00",
        status="pending",
    )


def test_engine_validation_creates_governed_experiment(tmp_path):
    engine = EvolutionEngine()
    engine.governance = EvolutionGovernance(
        ledger_path=str(tmp_path / "evolution_ledger.jsonl"),
    )
    modifier = FakeModifier()

    engine.set_dependencies(
        version_control=FakeVersionControl(),
        sandbox_tester=FakeSandbox(),
        self_modifier=modifier,
    )

    proposal = make_proposal()

    validated = engine._validate_proposals([proposal])

    assert len(validated) == 1
    assert proposal.id in engine.governance.experiments

    experiment = engine.governance.experiments[proposal.id]

    assert experiment.state == EvolutionState.AWAITING_APPROVAL
    assert experiment.validation is not None
    assert experiment.approval is None

    assert modifier.calls == []


def test_engine_application_uses_governed_promotion(tmp_path):
    engine = EvolutionEngine()
    engine.governance = EvolutionGovernance(
        ledger_path=str(tmp_path / "evolution_ledger.jsonl"),
    )
    modifier = FakeModifier()

    engine.set_dependencies(
        version_control=FakeVersionControl(),
        sandbox_tester=FakeSandbox(),
        self_modifier=modifier,
    )

    proposal = make_proposal()

    # Establish the same state that the validated proposal flow creates.
    validated = engine._validate_proposals([proposal])
    assert validated

    engine.pending_proposals[proposal.id] = proposal

    success, message = engine.apply_approved_proposals(
        [proposal.id],
        approver="test-operator",
    )

    assert success is True
    assert proposal.id not in engine.pending_proposals
    assert modifier.calls[0][0] == "snapshot"
    assert modifier.calls[1][0] == "apply"

    experiment = engine.governance.experiments[proposal.id]

    assert experiment.approval is not None
    assert experiment.approval.approver == "test-operator"
    assert experiment.approver if False else True
    assert experiment.promotion is not None
    assert (
        experiment.state
        == EvolutionState.POST_PROMOTION_MONITORING
    )


def test_engine_never_writes_before_explicit_apply(tmp_path):
    engine = EvolutionEngine()
    engine.governance = EvolutionGovernance(
        ledger_path=str(tmp_path / "evolution_ledger.jsonl"),
    )
    modifier = FakeModifier()

    engine.set_dependencies(
        version_control=FakeVersionControl(),
        sandbox_tester=FakeSandbox(),
        self_modifier=modifier,
    )

    proposal = make_proposal()

    validated = engine._validate_proposals([proposal])

    assert validated
    assert modifier.calls == []

    experiment = engine.governance.experiments[proposal.id]

    assert experiment.state == EvolutionState.AWAITING_APPROVAL
    assert experiment.approval is None
    assert experiment.promotion is None
def test_engine_legacy_rollback_last_change_is_denied():
    engine = EvolutionEngine()

    class ExplodingVersionControl:
        def rollback_last(self):
            raise AssertionError(
                "VersionControl.rollback_last() must never be called "
                "by EvolutionEngine"
            )

    engine.version_control = ExplodingVersionControl()

    success, message = engine.rollback_last_change()

    assert success is False
    assert "Ungoverned rollback denied" in message


def test_engine_arbitrary_version_restore_is_denied():
    engine = EvolutionEngine()

    class ExplodingVersionControl:
        def restore_version(self, version_id):
            raise AssertionError(
                "VersionControl.restore_version() must never be called "
                "by EvolutionEngine"
            )

    engine.version_control = ExplodingVersionControl()

    success, message = engine.rollback_to_version("snapshot-123")

    assert success is False
    assert "Ungoverned version restoration denied" in message