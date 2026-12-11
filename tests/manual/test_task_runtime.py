import time

from core.runtime.task_runtime import (
    TaskRuntime
)

print("STARTING TASK RUNTIME TEST")

runtime = TaskRuntime(
    task_id="task_001",
    task_name="browser_research",
    workspace_path="workspace/runtime/active/task_001"
)

print("\nINITIAL")
print(runtime.to_dict())

runtime.start()

time.sleep(1)

runtime.heartbeat()

print("\nRUNNING")
print(runtime.to_dict())

runtime.complete()

print("\nCOMPLETED")
print(runtime.to_dict())