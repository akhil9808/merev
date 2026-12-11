from core.runtime.worker_manager import WorkerManager
from core.runtime.runtime_kernel import RuntimeKernel


def dummy():

    return "hello"


kernel = RuntimeKernel()

manager = WorkerManager(kernel)

manager.register(
    "memory_worker",
    dummy,
    metadata={
        "capabilities": [
            "retrieval",
            "embedding",
            "ranking",
        ]
    },
)

manager.register(
    "python_worker",
    dummy,
    metadata={
        "capabilities": [
            "python",
            "debugging",
            "coding",
        ]
    },
)

print(
    manager.find_best_worker(
        "retrieval"
    )
)

print(
    manager.find_best_worker(
        "python"
    )
)