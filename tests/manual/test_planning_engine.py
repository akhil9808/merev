from pprint import pprint

from core.planning.planning_engine import (
    PlanningEngine
)


print(
    "STARTING PLANNING ENGINE TEST"
)

engine = PlanningEngine()

result = engine.plan(
    "Build autonomous AI OS with advanced memory and reasoning"
)

print()
print("PLAN RESULT")
pprint(result)

print()
print("SUMMARY")
pprint(
    engine.summary()
)