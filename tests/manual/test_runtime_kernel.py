import time

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

print("STARTING RUNTIME KERNEL TEST")

kernel = RuntimeKernel()

# ---------------------------------------------------------
# LISTENERS
# ---------------------------------------------------------

def on_created(payload):

    print(
        "\nEVENT: runtime_created"
    )

    print(payload)


def on_started(payload):

    print(
        "\nEVENT: runtime_started"
    )

    print(payload)


def on_completed(payload):

    print(
        "\nEVENT: runtime_completed"
    )

    print(payload)


kernel.event_bus.subscribe(
    "runtime_created",
    on_created
)

kernel.event_bus.subscribe(
    "runtime_started",
    on_started
)

kernel.event_bus.subscribe(
    "runtime_completed",
    on_completed
)

# ---------------------------------------------------------
# BOOT
# ---------------------------------------------------------

kernel.boot()

# ---------------------------------------------------------
# CREATE
# ---------------------------------------------------------

runtime = kernel.create_runtime(
    task_name="browser_agent",
    metadata={
        "source": "kernel_test"
    }
)

# ---------------------------------------------------------
# START
# ---------------------------------------------------------

kernel.start_runtime(runtime)

time.sleep(1)

# ---------------------------------------------------------
# HEARTBEAT
# ---------------------------------------------------------

kernel.heartbeat(runtime)

# ---------------------------------------------------------
# COMPLETE
# ---------------------------------------------------------

kernel.complete_runtime(runtime)

print("\nACTIVE")

print(
    kernel.active_runtimes()
)