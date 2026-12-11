from pprint import pprint

from core.kernel.cognitive_kernel import (
    CognitiveKernel
)


print(
    "STARTING COGNITIVE KERNEL TEST"
)

kernel = CognitiveKernel()

print()
print("THINK TEST")

think_result = kernel.think(
    "build autonomous cognition architecture"
)

pprint(
    think_result
)

print()
print("REFLECTION TEST")

reflection = (
    kernel.reflect()
)

pprint(
    reflection
)

print()
print("EVOLUTION TEST")

evolution = kernel.evolve({

    "memory_count": 10,

    "reflection_depth": 2,

    "planning_nodes": 4,

    "ontology_concepts": 8,
})

pprint(
    evolution
)

print()
print("KERNEL STATUS")

pprint(
    kernel.status()
)