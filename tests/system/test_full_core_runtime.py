from pprint import pprint

from core.runtime.runtime_brain import (
    RuntimeBrain
)

from core.reflection.reflection_engine import (
    ReflectionEngine
)

from core.planning.planning_engine import (
    PlanningEngine
)

from core.self_improvement.evolution_engine import (
    EvolutionEngine
)

from core.execution.execution_engine import (
    ExecutionEngine
)

from core.reasoning.reasoning_engine import (
    ReasoningEngine
)

from core.autonomy.autonomous_thinker import (
    AutonomousThinker
)

from core.daemon.cognition_daemon import (
    CognitionDaemon
)

from core.daemon.autonomous_cycle import (
    AutonomousCycle
)

from core.metacognition.meta_reasoner import (
    MetaReasoner
)

from core.simulation.future_state_engine import (
    FutureStateEngine
)



print(
    "STARTING FULL CORE RUNTIME TEST"
)

# =========================================================
# RUNTIME BRAIN
# =========================================================

brain = RuntimeBrain()

brain_result = brain.think(
    "improve autonomous cognition"
)

print()
print("RUNTIME BRAIN")
pprint(brain_result)

# =========================================================
# REASONING
# =========================================================

reasoning = ReasoningEngine()

reasoning_result = reasoning.reason(
    "improve rag reasoning memory"
)

print()
print("REASONING")
pprint(reasoning_result)

# =========================================================
# REFLECTION
# =========================================================

reflection = ReflectionEngine()

reflection_result = reflection.reflect()

print()
print("REFLECTION")
pprint(reflection_result)

# =========================================================
# PLANNING
# =========================================================

planner = PlanningEngine()

planning_result = planner.plan(
    "Build autonomous AI cognition"
)

print()
print("PLANNING")
pprint(planning_result)

# =========================================================
# EVOLUTION
# =========================================================

evolution = EvolutionEngine()

evolution_result = evolution.evolve({

    "memory_depth": 5,

    "reflection_depth": 4,

    "planning_depth": 3,

    "ontology_size": 10,
})

print()
print("EVOLUTION")
pprint(evolution_result)

# =========================================================
# EXECUTION
# =========================================================

execution = ExecutionEngine()

execution_result = (
    execution.execute_improvements([
        "Improve memory retrieval",
        "Expand ontology systems",
    ])
)

print()
print("EXECUTION")
pprint(execution_result)

# =========================================================
# AUTONOMOUS THINKER
# =========================================================

autonomous = AutonomousThinker(brain=brain)

autonomous_result = autonomous.think_cycle(

    query=
    "improve autonomous cognition",

    goals=[
        "Build Nexora AI OS"
    ]
)

print()
print("AUTONOMOUS THINKER")
pprint(autonomous_result)

# =========================================================
# DAEMON
# =========================================================

daemon = CognitionDaemon(
    autonomous_cycle=AutonomousCycle(
        thinker=AutonomousThinker(brain=brain)
    )
)

daemon_result = daemon.run_cycle(

    query=
    "improve semantic cognition",

    goals=[
        "Improve reasoning"
    ]
)

print()
print("COGNITION DAEMON")
pprint(daemon_result)

# =========================================================
# METACOGNITION
# =========================================================

meta = MetaReasoner()

meta_result = meta.reason(

    cognition_result={

        "thought": {

            "memory_results": [],

            "query_concepts": [],

            "synthesis": {
                "concepts": [],
            }
        }
    },

    capabilities=[
        "persistent cognition",
        "autonomous reflection",
    ]
)

print()
print("METACOGNITION")
pprint(meta_result)

# =========================================================
# SIMULATION
# =========================================================

simulation = FutureStateEngine()

simulation_result = simulation.simulate_future(
    "improve autonomous cognition"
)

print()
print("SIMULATION")
pprint(simulation_result)

# =========================================================
# FINAL STATUS
# =========================================================

print()
print(
    "FULL CORE TEST COMPLETED"
)
