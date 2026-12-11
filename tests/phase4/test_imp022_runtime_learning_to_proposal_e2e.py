from pathlib import Path
from tempfile import mkdtemp

from core.learning.learning_artifacts import (
    ExperienceRecord,
    OutcomeRecord,
)
from core.learning.experience_learner import ExperienceLearner
from core.learning.experience_evaluator import (
    ExperienceArtifactEvaluator,
)
from core.learning.experience_lesson_adapter import (
    ExperienceLessonAdapter,
)
from core.learning.learning_approval_service import (
    LearningApprovalService,
)
from core.memory_hub import MemoryHub
from core.self_improvement.evolution_engine import EvolutionEngine
from core.self_improvement.improvement_proposal_store import (
    ImprovementProposalStore,
)
from core.self_improvement.learning_improvement_coordinator import (
    LearningImprovementCoordinator,
)


def make_experience(experience_id, *, success=True):
    outcome = OutcomeRecord(
        outcome_id=f"outcome-{experience_id}",
        status="success" if success else "failure",
        goal_satisfied=success,
        summary=(
            "Task completed successfully."
            if success
            else "Task failed."
        ),
        failure_reason=(
            None
            if success
            else "Insufficient source coverage."
        ),
        evidence_ids=[f"evidence-{experience_id}"],
        quality_score=0.90 if success else 0.40,
        confidence_score=0.90 if success else 0.60,
    )

    return ExperienceRecord(
        experience_id=experience_id,
        task_id=f"task-{experience_id}",
        goal="Complete the research task",
        context={
            "task_class": "research_task",
            "conditions": ["web_available"],
        },
        state={
            "phase": "execution",
        },
        actions=[
            "retrieve_context",
            "analyze_information",
            "produce_answer",
        ],
        tools=[
            "web_search",
        ],
        retrieved_memory_ids=[
            f"memory-{experience_id}",
        ],
        selected_artifact_ids=[],
        outcome=outcome,
        observations=[
            "Retrieved relevant context.",
            "Completed analysis.",
        ],
        execution_trace_ids=[
            f"trace-{experience_id}",
        ],
        environment_fingerprint={
            "platform": "test",
        },
    )


def make_real_learning_candidate():
    experiences = [
        make_experience("imp022-exp-001", success=True),
        make_experience("imp022-exp-002", success=True),
        make_experience("imp022-exp-003", success=True),
        make_experience("imp022-exp-004", success=False),
    ]

    learner = ExperienceLearner()

    artifact = learner.build_candidate(
        experiences,
        artifact_id="imp022-runtime-artifact",
    )

    assert artifact is not None

    evaluation = ExperienceArtifactEvaluator().evaluate(
        artifact
    )

    assert evaluation.decision == "accepted"

    candidate = ExperienceLessonAdapter().to_experience_lesson(
        artifact,
        evaluation,
    )

    assert candidate is not None
    assert candidate["type"] == "experience_lesson"
    assert candidate["status"] == "candidate"

    return artifact, candidate


def make_isolated_memory_hub(root):
    hub = MemoryHub._instance

    if hub is not None:
        hub._initialized = False

    hub = MemoryHub(
        storage_root=str(root),
    )

    hub.pending_learning = []
    hub._save_pending_learning()

    return hub


def test_imp022_real_runtime_learning_to_governed_proposal():
    tmpdir = mkdtemp(prefix="nexora_imp022_e2e_")
    storage_root = Path(tmpdir) / "memory"
    proposal_path = Path(tmpdir) / "proposals.json"

    artifact, candidate = make_real_learning_candidate()

    hub = make_isolated_memory_hub(storage_root)

    # ---------------------------------------------------------
    # Boundary 1:
    # Real learning artifact -> MemoryHub pending_review.
    # ---------------------------------------------------------
    assert hub.stage_learning(candidate) is True
    assert len(hub.pending_learning) == 1

    staged = hub.pending_learning[0]

    assert staged["candidate_id"] == artifact.artifact_id
    assert staged["type"] == "experience_lesson"
    assert staged["status"] == "pending_review"

    assert hub.get_approved_experience_lessons() == []

    # ---------------------------------------------------------
    # Boundary 2:
    # Explicit application-level approval.
    # ---------------------------------------------------------
    proposal_store = ImprovementProposalStore(
        str(proposal_path)
    )

    evolution_engine = EvolutionEngine()

    coordinator = LearningImprovementCoordinator(
        evolution_engine=evolution_engine,
        memory_hub=hub,
        improvement_proposal_store=proposal_store,
    )

    approval_service = LearningApprovalService(
        memory_hub=hub,
        learning_improvement_coordinator=coordinator,
    )

    result = approval_service.approve_learning_candidates(
        [artifact.artifact_id],
        min_confidence=70,
    )

    # ---------------------------------------------------------
    # Explicit approval happened.
    # ---------------------------------------------------------
    assert len(result["approved"]) == 1

    approved = result["approved"][0]

    assert approved["candidate_id"] == artifact.artifact_id
    assert approved["status"] == "approved"

    approved_lessons = (
        hub.get_approved_experience_lessons()
    )

    assert len(approved_lessons) == 1
    assert approved_lessons[0]["candidate_id"] == (
        artifact.artifact_id
    )
    assert approved_lessons[0]["status"] == "approved"

    # ---------------------------------------------------------
    # Real coordinator -> EvolutionEngine ->
    # ImprovementProposalStore.
    # ---------------------------------------------------------
    proposals = result["proposals"]

    assert len(proposals) == 1

    proposal = proposals[0]

    assert proposal["proposal_id"] == (
        f"improvement-{artifact.artifact_id}"
    )

    assert proposal["status"] == "pending_review"

    assert proposal["source"] == (
        "approved_experience_lesson"
    )

    assert proposal["execution_mode"] == "unsupported"

    assert proposal["evidence"]["candidate_id"] == (
        artifact.artifact_id
    )

    # The proposal preserves both provenance layers:
    # candidate/artifact identity and source experiences.
    assert proposal["evidence"][
        "supporting_experience_ids"
    ] == [
        "imp022-exp-001",
        "imp022-exp-002",
        "imp022-exp-003",
        "imp022-exp-004",
    ]

    # ---------------------------------------------------------
    # Persistence boundary.
    # ---------------------------------------------------------
    pending = proposal_store.list_pending()

    assert len(pending) == 1
    assert pending[0]["proposal_id"] == (
        proposal["proposal_id"]
    )
    assert pending[0]["status"] == "pending_review"

    # ---------------------------------------------------------
    # Governance boundary:
    # approval/staging does NOT execute or promote anything.
    # ---------------------------------------------------------
    assert proposal["execution_mode"] == "unsupported"
    assert "handler" not in proposal
    assert "tool_name" not in proposal
    assert "execute" not in proposal

    assert proposal_store.count() == {
        "pending": 1,
        "approved": 0,
        "rejected": 0,
        "total": 1,
    }
