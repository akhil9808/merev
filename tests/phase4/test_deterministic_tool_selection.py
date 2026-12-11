from core.agent_loop import AgentLoop
from core.planning.planning_engine import PlanningEngine


class FakeToolRegistry:
    def __init__(self):
        self.tools = {
            "aifiles_file_write",
            "aifiles_file_read",
            "web_search",
            "file",
            "system",
        }

    def list_tools(self):
        return list(self.tools)


def test_simple_create_file_gets_file_write_capability():
    planner = PlanningEngine()

    goal = "Create a file named nexora_demo.txt"

    plan, _ = planner.prepare_plan(
        goal,
        original_query=goal,
    )

    assert len(plan.steps) == 1
    assert plan.steps[0].capability == "file_write"
    assert plan.steps[0].original_query == goal


def test_planned_file_write_wins_over_heuristics():
    agent = AgentLoop.__new__(AgentLoop)
    registry = FakeToolRegistry()

    tool, desc = agent._select_tool(
        "Create file nexora_demo.txt with exact content: Hello from Nexora",
        registry,
        planned_capability="file_write",
    )

    assert tool == "aifiles_file_write"
    assert desc == "filesystem write"


def test_planned_file_read_wins_over_heuristics():
    agent = AgentLoop.__new__(AgentLoop)
    registry = FakeToolRegistry()

    tool, desc = agent._select_tool(
        "Read file nexora_demo.txt",
        registry,
        planned_capability="file_read",
    )

    assert tool == "aifiles_file_read"
    assert desc == "filesystem read"


def test_unplanned_generic_selection_still_works():
    agent = AgentLoop.__new__(AgentLoop)
    registry = FakeToolRegistry()

    tool, desc = agent._select_tool(
        "search latest AI architecture research",
        registry,
    )

    assert tool == "web_search"
    assert desc == "web search"


def test_missing_planned_tool_fails_closed():
    agent = AgentLoop.__new__(AgentLoop)

    class MissingRegistry:
        def list_tools(self):
            return ["web_search"]

    try:
        agent._select_tool(
            "Create file nexora_demo.txt",
            MissingRegistry(),
            planned_capability="file_write",
        )
    except RuntimeError as exc:
        assert "unavailable" in str(exc).lower()
    else:
        raise AssertionError(
            "Missing planned filesystem tool did not fail closed."
        )
