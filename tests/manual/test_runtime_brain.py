from core.runtime.runtime_brain import (
    RuntimeBrain
)

print(
    "STARTING RUNTIME BRAIN TEST"
)

brain = RuntimeBrain()

result = brain.think(
    query="AI research",
    limit=5,
)

print()
print("THINK RESULT")
print(result)

print()
print("SUMMARY")
print(
    brain.summary()
)   