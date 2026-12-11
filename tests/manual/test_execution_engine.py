from pprint import pprint

from core.execution.execution_engine import (
    ExecutionEngine
)


print(
    "STARTING EXECUTION ENGINE TEST"
)

engine = ExecutionEngine()

improvements = [

    "Expand episodic and semantic memory ingestion",

    "Increase reflection analysis depth",

    "Enhance planning decomposition complexity",

    "Expand ontology and concept relationships",
]

result = (
    engine.execute_improvements(
        improvements
    )
)

print()
print("EXECUTION RESULT")
pprint(result)

print()
print("SUMMARY")
pprint(
    engine.summary()
)