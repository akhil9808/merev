import time

from core.runtime.runtime_manager import (
    RuntimeManager
)

print("STARTING RUNTIME MANAGER TEST")

manager = RuntimeManager()

runtime = manager.create_runtime(
    "browser_agent",
    metadata={
        "source": "manual_test"
    }
)

print("\nRUNTIME CREATED")
print(runtime.to_dict())

task_id = runtime.task_id

manager.start_runtime(task_id)

time.sleep(1)

manager.heartbeat(task_id)

print("\nRUNNING")
print(
    manager.get_runtime(task_id).to_dict()
)

manager.complete_runtime(task_id)

print("\nCOMPLETED")
print(
    manager.get_runtime(task_id).to_dict()
)

print("\nACTIVE RUNTIMES")
print(
    manager.list_active_runtimes()
)

manager.remove_runtime(task_id)

print("\nAFTER REMOVE")
print(
    manager.list_active_runtimes()
)