from core.runtime.runtime_decision_engine import (
    RuntimeDecisionEngine
)

print(
    "STARTING DECISION ENGINE TEST"
)

engine = RuntimeDecisionEngine()

engine.observe(
    "runtime_failed",
    {
        "runtime_id": "rt_fail"
    }
)

decision = engine.decide(
    {
        "status": "failed"
    }
)

print()
print("DECISION")
print(decision)

print()
print("EVENTS")
print(
    engine.events()
)

print()
print("SUMMARY")
print(
    engine.summary()
)