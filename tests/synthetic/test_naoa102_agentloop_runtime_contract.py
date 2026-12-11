from unittest.mock import Mock

import pytest

from core.agent_loop import AgentLoop
from core.kernel.execution.execution_runtime import ExecutionRuntime


class FakeCognitivePipeline:
    """Minimal dependency for testing AgentLoop runtime ownership."""


def test_agent_loop_requires_execution_runtime():
    with pytest.raises(TypeError):
        AgentLoop(
            cognitive_pipeline=FakeCognitivePipeline(),
        )


def test_agent_loop_uses_injected_execution_runtime():
    runtime = ExecutionRuntime()

    loop = AgentLoop(
        memory_hub=Mock(),
        knowledge_engine=Mock(),
        cognitive_pipeline=FakeCognitivePipeline(),
        execution_runtime=runtime,
    )

    assert loop.runtime is runtime
