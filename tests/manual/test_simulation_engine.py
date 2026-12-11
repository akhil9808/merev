from pprint import pprint

from core.simulation.future_state_engine import (
    FutureStateEngine
)


print(
    "STARTING SIMULATION ENGINE TEST"
)

engine = (
    FutureStateEngine()
)

result = engine.simulate_future(
    "improve autonomous cognition"
)

print()
pprint(result)