from core.cognition.memory_orchestrator import MemoryOrchestrator


class FakeQueryEngine:

    def __init__(self):
        self.calls = []

    def search_text(self, query, limit=5):

        self.calls.append(
            {
                "query": query,
                "limit": limit,
            }
        )

        return [
            {
                "score": 42.0,
                "file_name": "wave3d.txt",
                "category": "knowledge",
                "summary": (
                    "WAVE3D-LEARNED-SENTINEL "
                    "persisted learned knowledge"
                ),
                "path": "/wave3d/wave3d.txt",
                "keywords": [
                    "WAVE3D-LEARNED-SENTINEL"
                ],
                "tags": ["wave3d"],
            }
        ]


class FakeRanker:

    def __init__(self):
        self.calls = []

    def rank(self, query, memories):

        self.calls.append(
            {
                "query": query,
                "memories": memories,
            }
        )

        return [
            {
                **memories[0],
                "rank_score": 99.0,
                "matched_concepts": ["wave3d"],
            }
        ]


class FakeGraph:

    def __init__(self):
        self.calls = []

    def find_nodes(self, name):

        self.calls.append(name)

        return [
            {
                "id": "wave3d-node",
                "type": "concept",
                "name": (
                    "WAVE3D-KNOWLEDGE-SENTINEL"
                ),
                "metadata": {
                    "source": "wave3d"
                },
            }
        ]


def make_orchestrator():

    orch = MemoryOrchestrator.__new__(
        MemoryOrchestrator
    )

    # The fixture bypasses __init__ intentionally. Initialize the canonical optional semantic-memory seam explicitly so graph-only tests exercise the legacy path.
    orch.memory_hub = None
    orch.memory_query_engine = (
        FakeQueryEngine()
    )

    orch.memory_ranker = FakeRanker()

    orch.knowledge_graph = FakeGraph()

    orch._retrieve_relationships = (
        lambda query: [
            {
                "relationship":
                    "WAVE3D-RELATIONSHIP-SENTINEL"
            }
        ]
    )

    return orch


def test_memory_retrieval_uses_query_engine_then_ranker():

    orch = make_orchestrator()

    result = orch._retrieve_memories(
        "WAVE3D-LEARNED-SENTINEL"
    )

    assert (
        orch.memory_query_engine.calls
        == [
            {
                "query":
                    "WAVE3D-LEARNED-SENTINEL",
                "limit": 5,
            }
        ]
    )

    assert len(
        orch.memory_ranker.calls
    ) == 1

    assert (
        orch.memory_ranker.calls[0]["query"]
        == "WAVE3D-LEARNED-SENTINEL"
    )

    assert result

    assert (
        "WAVE3D-LEARNED-SENTINEL"
        in repr(result)
    )


def test_knowledge_retrieval_uses_find_nodes():

    orch = make_orchestrator()

    result = orch._retrieve_knowledge(
        "WAVE3D-KNOWLEDGE-SENTINEL"
    )

    assert (
        orch.knowledge_graph.calls
        == [
            "WAVE3D-KNOWLEDGE-SENTINEL"
        ]
    )

    assert result

    assert (
        "WAVE3D-KNOWLEDGE-SENTINEL"
        in repr(result)
    )


def test_build_context_contains_memory_knowledge_relationships():

    orch = make_orchestrator()

    context = orch.build_context(
        "WAVE3D-CONTEXT-QUERY"
    )

    assert context["relevant_memories"]
    assert context["knowledge"]
    assert context["relationships"]

    assert (
        "WAVE3D-LEARNED-SENTINEL"
        in repr(
            context["relevant_memories"]
        )
    )

    assert (
        "WAVE3D-KNOWLEDGE-SENTINEL"
        in repr(
            context["knowledge"]
        )
    )

    assert (
        "WAVE3D-RELATIONSHIP-SENTINEL"
        in repr(
            context["relationships"]
        )
    )


def test_retrieved_context_reaches_execution_context():

    orch = make_orchestrator()

    context = orch.build_context(
        "WAVE3D-EXECUTION-QUERY"
    )

    captured = {}

    class FakeWorkerManager:

        def worker_exists(self, name):

            return name == "research_worker"

        def execute(
            self,
            worker_name,
            agent_name,
            kwargs,
        ):

            captured["worker_name"] = (
                worker_name
            )

            captured["task_context"] = (
                kwargs["task_context"]
            )

            return {
                "ok": True
            }

    class FakeState:

        user_input = (
            "WAVE3D-EXECUTION-QUERY"
        )

        intent = "research"

        goal = (
            "Use retrieved learned knowledge"
        )

        reasoning_output = {
            "memory_context": context
        }

        execution_plan = [
            {
                "step": 1,
                "action": "research_worker",
            }
        ]

        execution_results = []

        def set_stage(self, value):
            pass

        def add_error(self, value):
            pass

    from core.cognition.cognitive_pipeline import (
        CognitivePipeline
    )

    pipeline = CognitivePipeline.__new__(
        CognitivePipeline
    )

    pipeline.worker_manager = (
        FakeWorkerManager()
    )

    state = FakeState()

    pipeline._execute(state)

    task_context = captured[
        "task_context"
    ]

    execution_memory = (
        task_context.memory_context
    )

    assert (
        "WAVE3D-LEARNED-SENTINEL"
        in repr(execution_memory)
    )

    assert (
        "WAVE3D-KNOWLEDGE-SENTINEL"
        in repr(execution_memory)
    )

    assert (
        "WAVE3D-RELATIONSHIP-SENTINEL"
        in repr(execution_memory)
    )

    assert (
        captured["worker_name"]
        == "research_worker"
    )