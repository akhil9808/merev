from pprint import pprint

from core.reasoning.reasoning_engine import (
    ReasoningEngine
)


print(
    "STARTING REASONING ENGINE TEST"
)

engine = ReasoningEngine()

result = engine.reason(
    "improve rag memory reasoning architecture for ai agents"
)

print()
print("RESULT")
pprint(result)
