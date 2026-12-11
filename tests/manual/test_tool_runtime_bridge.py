from core.runtime.runtime_context import (
    RuntimeContext
)

from core.runtime.tool_runtime_bridge import (
    ToolRuntimeBridge
)


def web_tool(
    context,
    query="",
):

    return {
        "query": query,
        "workspace": (
            context.workspace_path
        ),
    }


print(
    "STARTING TOOL BRIDGE TEST"
)

bridge = ToolRuntimeBridge()

bridge.register_tool(
    "web_search",
    web_tool,
)

ctx = RuntimeContext(
    runtime_id="runtime_001",
    task_name="research",
    workspace_path="workspace/runtime",
)

result = bridge.execute_tool(
    ctx,
    "web_search",
    query="Nexora AI OS",
)

print()
print("RESULT")
print(result)

print()
print("CONTEXT")
print(ctx.to_dict())

print()
print("STATUS")
print(
    bridge.status()
)