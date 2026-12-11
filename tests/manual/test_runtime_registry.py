from core.runtime.runtime_registry import (
    RuntimeRegistry
)

from core.runtime.task_runtime import (
    TaskRuntime
)

print("STARTING RUNTIME REGISTRY TEST")

registry = RuntimeRegistry()

runtime = TaskRuntime(
    task_id="runtime_001",
    task_name="semantic_search",
    workspace_path="workspace/runtime/active/runtime_001",
)

runtime.start()

registry.register_runtime(runtime)

print("\nREGISTERED")
print(registry.list_runtimes())

loaded = registry.get_runtime(
    "runtime_001"
)

print("\nLOADED")
print(loaded.to_dict())

runtime.complete()

registry.update_runtime(runtime)

updated = registry.get_runtime(
    "runtime_001"
)

print("\nUPDATED")
print(updated.to_dict())

registry.remove_runtime(
    "runtime_001"
)

print("\nFINAL")
print(registry.list_runtimes())