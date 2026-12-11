from core.observability.topology_graph import (
    TopologyGraph
)


print(
    "STARTING TOPOLOGY GRAPH TEST"
)

graph = TopologyGraph()

print()
print("SUMMARY")
print(graph.summary())

print()
print("ADJACENCY")
print(graph.adjacency_map())

print()
print("TRACE PATH")

nodes = graph.nodes()

if nodes:

    first_node = nodes[0]["node_id"]

    print(
        graph.trace_path(
            first_node
        )
    )

print()
print("CYCLES")
print(
    graph.detect_cycles()
)