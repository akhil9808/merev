from core.runtime.runtime_context import (
    RuntimeContext
)

print(
    "STARTING CONTEXT TEST"
)

ctx = RuntimeContext(
    runtime_id="runtime_001",
    task_name="research",
    workspace_path="workspace/test",
)

ctx.register_tool(
    "web_search"
)

ctx.register_tool(
    "filesystem"
)

print()
print("CONTEXT")
print(ctx.to_dict())

print()
print("HAS TOOL")
print(
    ctx.has_tool(
        "web_search"
    )
)

ctx.remove_tool(
    "web_search"
)

print()
print("AFTER REMOVE")
print(ctx.to_dict())