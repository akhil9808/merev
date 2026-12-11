import time

from core.runtime.runtime_registry import (
    RuntimeRegistry
)

from core.runtime.runtime_recovery import (
    RuntimeRecovery
)

from core.runtime.task_runtime import (
    TaskRuntime
)

print("STARTING RUNTIME RECOVERY TEST")

registry = RuntimeRegistry()

recovery = RuntimeRecovery()

runtime = TaskRuntime(
    task_id="recovery_test",
    task_name="browser_agent",
    workspace_path="workspace/runtime/active/recovery_test",
)

runtime.start()

registry.register_runtime(runtime)

print("\nACTIVE RUNTIMES")
active = recovery.recover_active_runtimes()

for r in active:
    print(r.to_dict())

print("\nWAITING...")
time.sleep(2)

runtime.last_heartbeat -= 3600

registry.update_runtime(runtime)

print("\nSTALE RUNTIMES")
stale = recovery.detect_stale_runtimes(
    stale_after_minutes=1
)

for r in stale:
    print(r.to_dict())

print("\nMARK FAILED")

for r in stale:

    recovery.mark_runtime_failed(
        r,
        "Heartbeat timeout"
    )

    print(r.to_dict())

print("\nCLEANUP")
removed = recovery.cleanup_completed_runtimes()

print(removed)