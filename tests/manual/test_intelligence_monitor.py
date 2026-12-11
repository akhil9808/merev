from pprint import pprint

from core.autonomy.intelligence_monitor import (
    IntelligenceMonitor
)


print(
    "STARTING INTELLIGENCE MONITOR TEST"
)

monitor = (
    IntelligenceMonitor()
)

result = monitor.monitor({

    "issues": [
        "Semantic extraction depth is weak",
        "Memory retrieval quality is low",
    ],

    "research_topics": [
        "ontology expansion",
    ],

    "thought": {
        "query_concepts": [
            "AI Agent",
        ],

        "memory_results": [
            "memory",
        ],
    }
})

print()
pprint(result)