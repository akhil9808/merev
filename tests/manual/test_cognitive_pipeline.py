from core.cognition.cognitive_pipeline import (
    CognitivePipeline
)


print(
    "STARTING COGNITIVE PIPELINE TEST"
)

pipeline = CognitivePipeline()

state = pipeline.process(
    (
        "Research AI memory systems "
        "and summarize findings"
    )
)

print()
print("FINAL STATE")
print(state.to_dict())

print()
print("SUCCESS")
print(state.success)

print()
print("CURRENT STAGE")
print(state.current_stage)

print()
print("INTENT")
print(state.intent)

print()
print("PLAN")
print(state.execution_plan)

print()
print("EXECUTION RESULTS")
print(state.execution_results)

print()
print("REFLECTION")
print(state.reflection_output)

print()
print("MEMORY")
print(state.memory_updates)