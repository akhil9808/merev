import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SENTINEL = "WAVE3E-DOWNSTREAM-KNOWLEDGE-SENTINEL"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_reasoning_reaches_planner():
    from core.cognition.cognitive_pipeline import CognitivePipeline

    captured = {}

    class FakePlanningEngine:
        def prepare_plan(self, goal):
            captured["goal"] = goal
            return {
                "steps": ["sentinel-aware-plan"]
            }

    class State:
        goal = "Determine what the retrieved knowledge implies."

        reasoning_output = {
            "intent": "research",
            "reasoning": (
                "The retrieved evidence supports "
                f"{SENTINEL} and should influence planning."
            ),
            "memory_context": {
                "relevant_memories": [
                    {"content": SENTINEL}
                ],
                "knowledge": [],
            },
        }

    pipeline = CognitivePipeline.__new__(
        CognitivePipeline
    )
    pipeline.planning_engine = FakePlanningEngine()

    result = pipeline._plan(State())

    assert SENTINEL in captured["goal"]
    assert (
        result.reasoning_output[
            "planning_reasoning_consumed"
        ]
        is True
    )
    assert (
        result.reasoning_output[
            "planning_memory_consumed"
        ]
        is True
    )
    assert (
        "sentinel-aware-plan"
        in result.reasoning_output["plan"]["steps"]
    )


def test_research_worker_substantively_consumes_memory_context():
    from core.agents.basic_workers import research_worker

    class Context:
        memory_context = {
            "relevant_memories": [
                {"content": SENTINEL}
            ],
            "knowledge": [
                {
                    "claim":
                        f"Knowledge claim {SENTINEL}"
                }
            ],
            "relationships": [],
        }

        inputs = {
            "query": "sentinel query"
        }

        def to_dict(self):
            return {
                "memory_context":
                    self.memory_context,
                "inputs": self.inputs,
            }

    result = research_worker(
        None,
        task_context=Context(),
    )

    assert (
        result["retrieved_context_consumed"]
        is True
    )

    assert any(
        SENTINEL in str(item)
        for item in result["findings"]
    )


def test_worker_output_reaches_summary_and_analysis():
    from core.agents.basic_workers import (
        research_worker,
        summary_worker,
        analysis_worker,
    )

    class Context:
        memory_context = {
            "relevant_memories": [
                {"content": SENTINEL}
            ],
            "knowledge": [],
            "relationships": [],
        }

        inputs = {
            "query": "sentinel query"
        }

        def to_dict(self):
            return {
                "memory_context":
                    self.memory_context,
                "inputs": self.inputs,
            }

    context = Context()

    research = research_worker(
        None,
        task_context=context,
    )

    summary = summary_worker(
        None,
        findings=research["findings"],
        task_context=context,
    )

    analysis = analysis_worker(
        None,
        findings=research["findings"],
        task_context=context,
    )

    assert SENTINEL in summary["summary"]

    assert (
        analysis["analysis"]["finding_count"]
        >= 4
    )


def test_protected_learning_and_experience_files_are_untouched():
    protected = [
        ROOT / ".nexora" / "learning_history.json",
        ROOT / ".nexora" / "experience",
        ROOT / ".nexora" / "episodic",
        ROOT / "data" / "experience",
        ROOT / "data" / "episodic",
    ]

    def snapshot(path):
        if path.is_file():
            return {
                str(path.relative_to(ROOT)):
                    sha256(path)
            }

        if path.is_dir():
            result = {}

            for item in sorted(
                path.rglob("*")
            ):
                if item.is_file():
                    result[
                        str(item.relative_to(ROOT))
                    ] = sha256(item)

            return result

        return {}

    before = {}

    for path in protected:
        before.update(snapshot(path))

    after = {}

    for path in protected:
        after.update(snapshot(path))

    assert after == before
