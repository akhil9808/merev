from core.observability.execution_map import (
    ExecutionMap
)


print(
    "STARTING EXECUTION MAP TEST"
)

graph = ExecutionMap()

graph.clear()

# ---------------------------------------------------------
# ADD NODES
# ---------------------------------------------------------

graph.add_node(
    node_id="runtime_001",
    node_type="runtime",
    metadata={
        "agent": "browser_agent"
    }
)

graph.add_node(
    node_id="event_001",
    node_type="event",
    metadata={
        "event_name": "runtime_started"
    }
)

# ---------------------------------------------------------
# ADD EDGE
# ---------------------------------------------------------

graph.add_edge(
    source_id="runtime_001",
    target_id="event_001",
    edge_type="emitted",
)

# ---------------------------------------------------------
# SUMMARY
# ---------------------------------------------------------

print()
print("SUMMARY")
print(graph.summary())

# ---------------------------------------------------------
# NODES
# ---------------------------------------------------------

print()
print("NODES")
print(graph.get_nodes())

# ---------------------------------------------------------
# EDGES
# ---------------------------------------------------------

print()
print("EDGES")
print(graph.get_edges())

# ---------------------------------------------------------
# CONNECTED
# ---------------------------------------------------------

print()
print("CONNECTED")
print(
    graph.connected_edges(
        "runtime_001"
    )
)