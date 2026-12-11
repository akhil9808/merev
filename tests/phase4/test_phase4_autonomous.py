from __future__ import annotations


class RecordingBrain:
    """
    Minimal behavioral double implementing the public RuntimeBrain
    contract. This proves AutonomousThinker consumes the injected
    canonical brain rather than silently constructing another one.
    """

    def __init__(self):
        self.calls = []

    def think(self, query: str, limit: int = 5) -> dict:
        self.calls.append(("think", query, limit))
        return {
            "memory_results": [],
            "query": query,
            "query_concepts": [],
            "synthesis": {
                "concepts": [],
                "dominant_concepts": [],
                "observations": [],
            },
        }


def test_phase4_autonomous_runtime_brain_injection():
    from core.runtime.runtime_brain import RuntimeBrain
    from core.autonomy.autonomous_thinker import AutonomousThinker

    brain = RuntimeBrain()
    thinker = AutonomousThinker(brain=brain)

    assert thinker is not None
    assert thinker.brain is brain


def test_phase4_autonomous_runtime_uses_injected_brain():
    from core.autonomy.autonomous_thinker import AutonomousThinker

    brain = RecordingBrain()
    thinker = AutonomousThinker(brain=brain)

    result = thinker.think_cycle(
        query="phase4 autonomous proof",
        goals=["validate canonical autonomous reasoning"],
    )

    assert isinstance(result, dict)
    assert brain.calls, "AutonomousThinker did not use the injected brain."
    assert brain.calls[0][0] == "think"

    # The canonical think_cycle() result exposes the originating
    # query inside the nested thought contract.
    assert "cycle" in result
    assert "thought" in result
    assert isinstance(result["thought"], dict)
    assert result["thought"].get("query") == "phase4 autonomous proof"

    # The cycle must report actual autonomous work rather than
    # merely echoing the input.
    assert "issues" in result
    assert "research_topics" in result


def test_phase4_autonomous_stack_components_are_live():
    from core.runtime.runtime_brain import RuntimeBrain
    from core.autonomy.autonomous_thinker import AutonomousThinker
    from core.execution.action_router import ActionRouter
    from core.execution.execution_engine import ExecutionEngine
    from core.self_improvement.improvement_generator import ImprovementGenerator

    brain = RuntimeBrain()
    thinker = AutonomousThinker(brain=brain)

    router = ActionRouter()
    executor = ExecutionEngine()
    generator = ImprovementGenerator()

    assert thinker is not None
    assert router is not None
    assert executor is not None
    assert generator is not None


def test_phase4_autonomous_contract_rejects_missing_brain():
    from core.autonomy.autonomous_thinker import AutonomousThinker

    rejected = False

    try:
        AutonomousThinker()
    except (TypeError, ValueError, RuntimeError):
        rejected = True

    assert rejected, (
        "AutonomousThinker accepted a missing canonical RuntimeBrain "
        "instead of failing closed."
    )

