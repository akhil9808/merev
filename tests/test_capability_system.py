from core.runtime.runtime_kernel import RuntimeKernel
from core.runtime.worker_manager import WorkerManager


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
            "ranking"
        ]
    }
)

manager.register(
    "python_worker",
    dummy,
    metadata={
        "capabilities": [
            "python",
            "coding",
            "debugging"
        ]
    }
)

manager.register(
    "browser_worker",
    dummy,
    metadata={
        "capabilities": [
            "browser",
            "search",
            "web"
        ]
    }
)

print("=" * 50)

print(
    manager.find_best_worker(
        "retrieval"
    )
)

print("=" * 50)

print(
    manager.find_best_worker(
        "python"
    )
)

print("=" * 50)

print(
    manager.find_best_worker(
        "browser"
    )
)