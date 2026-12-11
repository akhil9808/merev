import json
import subprocess
import sys
import time
from pathlib import Path
import pytest
from datetime import datetime, timezone

from automation.evolution_governance import (
    ApprovalReceipt,
    EvolutionGovernance,
    EvolutionState,
    GovernanceError,
    PromotionReceipt,
    RollbackReceipt,
    ValidationReceipt,
)


@pytest.fixture
def governance(tmp_path):
    return EvolutionGovernance(
        ledger_path=str(tmp_path / "evolution_ledger.jsonl"),
    )


def _experiment(g):
    content = "def improved():\n    return True\n"
    exp = g.create_experiment(
        "exp-001", "automation/example.py", "abc123", content, "Improve reliability"
    )
    return exp, content


def _advance_to_approval(g):
    exp, content = _experiment(g)
    g.begin_sandbox(exp.manifest.experiment_id)
    evidence = {"syntax": "pass", "tests": "pass"}
    g.record_validation(
        ValidationReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            passed=True,
            evidence_hash=g.hash_evidence(evidence),
            completed_at=datetime.now(timezone.utc).isoformat(),
            checks=evidence,
        )
    )
    return exp, content


def test_happy_path_reaches_monitoring(governance):
    exp, content = _advance_to_approval(governance)
    assert exp.state == EvolutionState.AWAITING_APPROVAL

    governance.record_approval(
        ApprovalReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            approved=True,
            approver="operator",
            approved_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    governance.record_snapshot(exp.manifest.experiment_id, "snap-001")
    governance.begin_promotion(exp.manifest.experiment_id, content, "snap-001")
    governance.record_promotion(
        PromotionReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            snapshot_id="snap-001",
            source_revision="abc123",
            changed_files=("automation/example.py",),
            promoted_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    assert exp.state == EvolutionState.POST_PROMOTION_MONITORING


def test_protected_and_experience_paths_are_denied(governance):
    for path in (
        "main.py",
        "core/orchestrator.py",
        ".nexora/learning_history.json",
        ".nexora/experience/session.json",
        "data/episodic/record.json",
    ):
        with pytest.raises(GovernanceError):
            governance.create_experiment("x-" + path.replace("/", "-"), path, "rev", "x = 1\n", "test")


def test_validation_must_precede_approval(governance):
    exp, _ = _experiment(governance)
    with pytest.raises(GovernanceError):
        governance.record_approval(
            ApprovalReceipt(
                experiment_id=exp.manifest.experiment_id,
                candidate_hash=exp.manifest.candidate_hash,
                approved=True,
                approver="operator",
                approved_at=datetime.now(timezone.utc).isoformat(),
            )
        )


def test_candidate_hash_cannot_change_after_validation(governance):
    exp, _ = _advance_to_approval(governance)
    governance.record_approval(
        ApprovalReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            approved=True,
            approver="operator",
            approved_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    governance.record_snapshot(exp.manifest.experiment_id, "snap-002")
    with pytest.raises(GovernanceError):
        governance.begin_promotion(exp.manifest.experiment_id, "tampered = True\n", "snap-002")


def test_failed_validation_is_rejected(governance):
    exp, _ = _experiment(governance)
    governance.begin_sandbox(exp.manifest.experiment_id)
    governance.record_validation(
        ValidationReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            passed=False,
            evidence_hash="failure",
            completed_at=datetime.now(timezone.utc).isoformat(),
            checks={"tests": "failed"},
        )
    )
    assert exp.state == EvolutionState.REJECTED


def test_rollback_requires_and_records_snapshot(governance):
    exp, content = _advance_to_approval(governance)
    governance.record_approval(
        ApprovalReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            approved=True,
            approver="operator",
            approved_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    governance.record_snapshot(exp.manifest.experiment_id, "snap-003")
    governance.begin_promotion(exp.manifest.experiment_id, content, "snap-003")
    governance.require_rollback(exp.manifest.experiment_id, "post-promotion regression")
    governance.record_rollback(
        RollbackReceipt(
            experiment_id=exp.manifest.experiment_id,
            snapshot_id="snap-003",
            reason="post-promotion regression",
            restored=True,
            verified_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    assert exp.state == EvolutionState.ROLLED_BACK


def test_governance_ledger_survives_restart(tmp_path):
    ledger = tmp_path / "evolution_ledger.jsonl"

    governance = EvolutionGovernance(
        ledger_path=str(ledger),
    )

    exp, content = _experiment(governance)
    governance.begin_sandbox(exp.manifest.experiment_id)

    evidence = {
        "syntax": "pass",
        "tests": "pass",
    }

    governance.record_validation(
        ValidationReceipt(
            experiment_id=exp.manifest.experiment_id,
            candidate_hash=exp.manifest.candidate_hash,
            passed=True,
            evidence_hash=governance.hash_evidence(evidence),
            completed_at=datetime.now(timezone.utc).isoformat(),
            checks=evidence,
        )
    )

    restarted = EvolutionGovernance(
        ledger_path=str(ledger),
    )

    restored = restarted.experiments[
        exp.manifest.experiment_id
    ]

    assert restored.state == EvolutionState.AWAITING_APPROVAL
    assert restored.validation is not None
    assert (
        restored.manifest.candidate_hash
        == exp.manifest.candidate_hash
    )
    assert restored.manifest.target_file == "automation/example.py"


def test_governance_ledger_detects_tampering(tmp_path):
    ledger = tmp_path / "evolution_ledger.jsonl"

    governance = EvolutionGovernance(
        ledger_path=str(ledger),
    )

    governance.create_experiment(
        "tamper-001",
        "automation/example.py",
        "rev1",
        "x = 2\n",
        "tamper detection",
    )

    lines = ledger.read_text(
        encoding="utf-8"
    ).splitlines()

    assert lines

    tampered = lines[0].replace(
        '"action":"experiment_created"',
        '"action":"tampered"',
        1,
    )

    ledger.write_text(
        tampered + "\n",
        encoding="utf-8",
    )

    with pytest.raises(GovernanceError):
        EvolutionGovernance(
            ledger_path=str(ledger),
        )

def test_governance_ledger_serializes_independent_process_writers(tmp_path):
    ledger = tmp_path / "evolution_ledger.jsonl"
    worker = tmp_path / "concurrency_worker.py"
    ready_001 = tmp_path / "ready-001"
    ready_002 = tmp_path / "ready-002"
    start_signal = tmp_path / "start"

    worker_code = """
import sys
import time
from pathlib import Path

repo_root = Path(sys.argv[5])
sys.path.insert(0, str(repo_root))

from automation.evolution_governance import EvolutionGovernance

ledger = sys.argv[1]
experiment_id = sys.argv[2]
ready_file = Path(sys.argv[3])
start_file = Path(sys.argv[4])

governance = EvolutionGovernance(
    ledger_path=ledger,
)

ready_file.write_text("ready", encoding="utf-8")

while not start_file.exists():
    time.sleep(0.01)

governance.create_experiment(
    experiment_id,
    "automation/example.py",
    "rev-" + experiment_id,
    "x = 1\\\\n",
    "cross-process concurrency regression",
)

print("WORKER COMPLETE:", experiment_id)
"""

    worker.write_text(worker_code, encoding="utf-8")

    commands = [
        [
            sys.executable,
            str(worker),
            str(ledger),
            "concurrent-001",
            str(ready_001),
            str(start_signal),
            str(Path.cwd()),
        ],
        [
            sys.executable,
            str(worker),
            str(ledger),
            "concurrent-002",
            str(ready_002),
            str(start_signal),
            str(Path.cwd()),
        ],
    ]

    processes = [
        subprocess.Popen(
            command,
            cwd=str(Path.cwd()),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for command in commands
    ]

    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            if ready_001.exists() and ready_002.exists():
                break
            if any(process.poll() is not None for process in processes):
                break
            time.sleep(0.01)

        assert ready_001.exists(), "worker 1 did not initialize"
        assert ready_002.exists(), "worker 2 did not initialize"

        start_signal.write_text("start", encoding="utf-8")

        results = [
            process.communicate(timeout=10)
            for process in processes
        ]

        for index, (stdout, stderr) in enumerate(results, start=1):
            assert processes[index - 1].returncode == 0, (
                f"worker {index} failed\\n"
                f"stdout:\\n{stdout}\\n"
                f"stderr:\\n{stderr}"
            )

        lines = ledger.read_text(encoding="utf-8").splitlines()

        assert len(lines) == 2

        records = [json.loads(line) for line in lines]

        assert {
            record["experiment"]["manifest"]["experiment_id"]
            for record in records
        } == {
            "concurrent-001",
            "concurrent-002",
        }

        assert records[0]["previous_hash"] == ""

        assert records[1]["previous_hash"] == records[0]["event_hash"]

        restarted = EvolutionGovernance(
            ledger_path=str(ledger),
        )

        assert set(restarted.experiments) == {
            "concurrent-001",
            "concurrent-002",
        }

    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait()

def test_failed_validation_is_persisted_in_ledger(tmp_path):
    ledger = tmp_path / "evolution_ledger.jsonl"

    governance = EvolutionGovernance(
        ledger_path=str(ledger),
        load_existing=False,
    )

    experiment = governance.create_experiment(
        experiment_id="exp-validation-rejected",
        target_file="automation/example.py",
        base_revision="base-001",
        candidate_content="print('candidate')\n",
        rationale="Test failed validation persistence",
    )

    governance.begin_sandbox(experiment.manifest.experiment_id)

    governance.record_validation(
        ValidationReceipt(
            experiment_id=experiment.manifest.experiment_id,
            candidate_hash=experiment.manifest.candidate_hash,
            passed=False,
            evidence_hash="evidence-failed",
            completed_at="2026-09-15T00:00:00+00:00",
            checks={"pytest": False},
        )
    )

    assert experiment.state == EvolutionState.REJECTED

    records = ledger.read_text(encoding="utf-8").splitlines()

    assert any(
        '"action":"validation_rejected"' in record
        for record in records
    )

    restored = EvolutionGovernance(
        ledger_path=str(ledger),
        load_existing=True,
    )

    loaded = restored.experiments[
        experiment.manifest.experiment_id
    ]

    assert loaded.state == EvolutionState.REJECTED
    assert loaded.validation is not None
    assert loaded.validation.passed is False


def test_rejected_approval_is_persisted_in_ledger(tmp_path):
    ledger = tmp_path / "evolution_ledger.jsonl"

    governance = EvolutionGovernance(
        ledger_path=str(ledger),
        load_existing=False,
    )

    experiment = governance.create_experiment(
        experiment_id="exp-approval-rejected",
        target_file="automation/example.py",
        base_revision="base-002",
        candidate_content="print('candidate')\n",
        rationale="Test rejected approval persistence",
    )

    governance.begin_sandbox(experiment.manifest.experiment_id)

    governance.record_validation(
        ValidationReceipt(
            experiment_id=experiment.manifest.experiment_id,
            candidate_hash=experiment.manifest.candidate_hash,
            passed=True,
            evidence_hash="evidence-passed",
            completed_at="2026-09-15T00:00:00+00:00",
            checks={"pytest": True},
        )
    )

    governance.record_approval(
        ApprovalReceipt(
            experiment_id=experiment.manifest.experiment_id,
            candidate_hash=experiment.manifest.candidate_hash,
            approved=False,
            approver="reviewer",
            approved_at="2026-09-15T00:00:00+00:00",
        )
    )

    assert experiment.state == EvolutionState.REJECTED

    records = ledger.read_text(encoding="utf-8").splitlines()

    assert any(
        '"action":"approval_rejected"' in record
        for record in records
    )

    restored = EvolutionGovernance(
        ledger_path=str(ledger),
        load_existing=True,
    )

    loaded = restored.experiments[
        experiment.manifest.experiment_id
    ]

    assert loaded.state == EvolutionState.REJECTED
    assert loaded.approval is not None
    assert loaded.approval.approved is False