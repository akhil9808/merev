from pprint import pprint

from core.autonomy.strategic_memory import (
    StrategicMemory
)

from core.autonomy.long_horizon_planner import (
    LongHorizonPlanner
)

from core.autonomy.priority_rebalancer import (
    PriorityRebalancer
)

from core.autonomy.capability_tracker import (
    CapabilityTracker
)


print(
    "STARTING ADAPTIVE COGNITION TEST"
)

memory = StrategicMemory()

memory.store_focus(
    "semantic cognition"
)

memory.store_focus(
    "autonomous reasoning"
)

planner = LongHorizonPlanner()

roadmap = planner.plan(
    memory.get_focus()
)

rebalancer = (
    PriorityRebalancer()
)

priorities = (
    rebalancer.rebalance(
        roadmap
    )
)

tracker = (
    CapabilityTracker()
)

tracker.track(
    "persistent cognition"
)

tracker.track(
    "autonomous reflection"
)

print()
pprint(roadmap)

print()
pprint(priorities)

print()
pprint(
    tracker.summary()
)