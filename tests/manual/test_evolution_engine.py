from pprint import pprint

from core.self_improvement.evolution_engine import (
    EvolutionEngine
)


print(
    "STARTING EVOLUTION ENGINE TEST"
)

engine = EvolutionEngine()

state = {

    "memory_count": 10,

    "reflection_depth": 2,

    "planning_nodes": 4,

    "ontology_concepts": 8,
}

result = engine.evolve(
    state
)

print()
print("EVOLUTION RESULT")
pprint(result)

print()
print("SUMMARY")
pprint(
    engine.summary()
)