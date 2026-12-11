from core.runtime.runtime_task_graph import (
    RuntimeTaskGraph
)

print(
    "STARTING TASK GRAPH TEST"
)

graph = RuntimeTaskGraph()

graph.add_task(
    "runtime_research"
)

graph.add_dependency(
    "runtime_summary",
    "runtime_research",
)

graph.add_dependency(
    "runtime_publish",
    "runtime_summary",
)

print()
print("GRAPH")
print(
    graph.graph()
)

print()
print("DEPENDENCIES")
print(
    graph.get_dependencies(
        "runtime_publish"
    )
)

print()
print("SUMMARY")
print(
    graph.summary()
)