import os
import sys

sys.path.insert(
    0,
    os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            ".."
        )
    )
)

from core.runtime.runtime_kernel import (
    RuntimeKernel
)

from core.runtime.task_runtime import (
    TaskRuntime
)

from core.runtime.worker_manager import (
    WorkerManager
)


# ---------------------------------------------------------
# HELPERS
# ---------------------------------------------------------

def section(title: str):

    print()
    print("=" * 50)
    print(f"  {title}")
    print("=" * 50)


def check(label: str, condition: bool):

    status = "PASS" if condition else "FAIL"

    print(f"  [{status}] {label}")

    if not condition:

        raise AssertionError(
            f"Test failed: {label}"
        )


# ---------------------------------------------------------
# SAMPLE WORKERS
# ---------------------------------------------------------

def add_worker(
    runtime: TaskRuntime,
    a: int = 0,
    b: int = 0,
):

    result = a + b

    print(
        f"  [add_worker] {runtime.task_id}: "
        f"{a} + {b} = {result}"
    )

    return {"sum": result}


def greet_worker(
    runtime: TaskRuntime,
    name: str = "World",
):

    msg = f"Hello, {name}!"

    print(
        f"  [greet_worker] {runtime.task_id}: "
        f"{msg}"
    )

    return {"message": msg}


def fail_worker(
    runtime: TaskRuntime,
):

    raise ValueError(
        "Intentional failure for test"
    )


# ---------------------------------------------------------
# TESTS
# ---------------------------------------------------------

def test_register_and_list():

    section("Register and List Workers")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "add_worker",
        add_worker
    )

    manager.register(
        "greet_worker",
        greet_worker,
        metadata={"version": "1.0"}
    )

    workers = manager.list_workers()

    check(
        "add_worker is registered",
        "add_worker" in workers
    )

    check(
        "greet_worker is registered",
        "greet_worker" in workers
    )

    check(
        "worker_exists returns True",
        manager.worker_exists("add_worker")
    )

    check(
        "worker_exists returns False for unknown",
        not manager.worker_exists("nonexistent")
    )


def test_get_worker():

    section("Get Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "add_worker",
        add_worker
    )

    worker = manager.get_worker("add_worker")

    check(
        "get_worker returns AgentWorker",
        worker is not None
    )

    check(
        "Worker name matches",
        worker.worker_name == "add_worker"
    )

    missing = manager.get_worker("missing")

    check(
        "get_worker returns None for unknown",
        missing is None
    )


def test_get_worker_info():

    section("Worker Info")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "greet_worker",
        greet_worker,
        heartbeat_interval=45,
        metadata={"owner": "team_a"}
    )

    info = manager.get_worker_info(
        "greet_worker"
    )

    check(
        "Info is not None",
        info is not None
    )

    check(
        "Info has registered_at",
        "registered_at" in info
    )

    check(
        "Heartbeat interval matches",
        info["heartbeat_interval"] == 45
    )

    check(
        "Metadata is stored",
        info["metadata"].get("owner") == "team_a"
    )


def test_execute_worker():

    section("Execute Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "add_worker",
        add_worker
    )

    result = manager.execute(
        worker_name="add_worker",
        agent_name="math_agent",
        kwargs={"a": 3, "b": 7},
    )

    check(
        "Execution succeeded",
        result["success"] is True
    )

    check(
        "Result contains WorkerResult",
        result["result"] is not None
    )

    worker_result = result["result"]

    check(
        "WorkerResult.success is True",
        worker_result.success is True
    )

    check(
        "Output contains sum",
        worker_result.output.get("sum") == 10
    )


def test_execute_unknown_worker():

    section("Execute Unknown Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    result = manager.execute(
        worker_name="does_not_exist",
    )

    check(
        "Execution fails gracefully",
        result["success"] is False
    )

    check(
        "Error message present",
        "Worker not found" in result["error"]
    )


def test_execute_failing_worker():

    section("Execute Failing Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "fail_worker",
        fail_worker
    )

    result = manager.execute(
        worker_name="fail_worker",
        agent_name="fail_agent",
    )

    check(
        "Execution returns result",
        result is not None
    )

    check(
        "Executor completed successfully",
        result["success"] is True
    )

    check(
        "WorkerResult.success is False",
        result["result"].success is False
    )

    check(
        "WorkerResult contains error",
        bool(result["result"].error)
    )


def test_unregister_worker():

    section("Unregister Worker")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "temp_worker",
        add_worker
    )

    check(
        "Worker exists before unregister",
        manager.worker_exists("temp_worker")
    )

    removed = manager.unregister("temp_worker")

    check(
        "unregister returns True",
        removed is True
    )

    check(
        "Worker no longer exists",
        not manager.worker_exists("temp_worker")
    )

    not_found = manager.unregister(
        "already_gone"
    )

    check(
        "unregister returns False for unknown",
        not_found is False
    )


def test_manager_status():

    section("Manager Status")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "add_worker",
        add_worker
    )

    manager.register(
        "greet_worker",
        greet_worker
    )

    status = manager.status()

    check(
        "Status has registered_workers count",
        status["registered_workers"] == 2
    )

    check(
        "Status has worker_names list",
        isinstance(
            status["worker_names"],
            list
        )
    )

    check(
        "Worker names in status",
        "add_worker" in status["worker_names"]
    )


def test_list_worker_info():

    section("List All Worker Info")

    kernel = RuntimeKernel()

    kernel.boot()

    manager = WorkerManager(kernel)

    manager.register(
        "add_worker",
        add_worker,
        metadata={"type": "math"}
    )

    manager.register(
        "greet_worker",
        greet_worker,
        metadata={"type": "text"}
    )

    all_info = manager.list_worker_info()

    check(
        "list_worker_info returns list",
        isinstance(all_info, list)
    )

    check(
        "Two workers in info list",
        len(all_info) == 2
    )

    names = [
        info["worker_name"]
        for info in all_info
    ]

    check(
        "Both workers present in info",
        "add_worker" in names
        and "greet_worker" in names
    )


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":

    print()
    print("Running: test_worker_manager.py")

    test_register_and_list()
    test_get_worker()
    test_get_worker_info()
    test_execute_worker()
    test_execute_unknown_worker()
    test_execute_failing_worker()
    test_unregister_worker()
    test_manager_status()
    test_list_worker_info()

    print()
    print("All tests passed.")
