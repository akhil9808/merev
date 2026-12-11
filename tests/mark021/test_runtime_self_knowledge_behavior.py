from core.agent_loop import AgentLoop
from core.runtime.runtime_brain import RuntimeBrain


class FakeProfile:
    def snapshot(self):
        return {
            "schema": "MARK-021-A.1",
            "capabilities": [
                {
                    "name": "browser_control",
                    "status": "available",
                },
                {
                    "name": "desktop_control",
                    "status": "restricted",
                },
            ],
        }

    def capability_status(self, name):
        return {
            "browser_control": "available",
            "desktop_control": "restricted",
        }.get(name, "unavailable")

    def describe(self, max_chars=2400):
        return (
            "Nexora capability profile MARK-021-A.1.\n"
            "Available: browser_control\n"
            "Restricted: desktop_control"
        )


def test_runtime_brain_exposes_profile():
    brain = RuntimeBrain.__new__(RuntimeBrain)
    brain.capability_profile = FakeProfile()

    assert brain.capability_snapshot()["schema"] == "MARK-021-A.1"
    assert brain.capability_status("browser_control") == "available"
    assert "browser_control" in brain.capability_description()


def test_agent_loop_answers_capability_question():
    loop = AgentLoop.__new__(AgentLoop)
    loop.capability_profile = FakeProfile()

    answer = loop._runtime_self_knowledge_response(
        "what can you do?"
    )

    assert answer is not None
    assert "browser_control" in answer
    assert "desktop_control" in answer


def test_agent_loop_ignores_normal_request():
    loop = AgentLoop.__new__(AgentLoop)
    loop.capability_profile = FakeProfile()

    assert (
        loop._runtime_self_knowledge_response(
            "write a python file"
        )
        is None
    )
