from core.reflection.reflection_engine import ReflectionEngine

engine = ReflectionEngine()

print("=" * 60)
print("REFLECTION ENGINE VALIDATION")
print("=" * 60)

trace = {
    "trace_id": "TRACE-001",
    "success": True,
    "confidence": 0.90,
    "usefulness": 0.95,
    "schema_compliance": 1.0,
    "retry_count": 1,
    "goal_satisfied": True,
    "confidence_verified": True,
    "observations": [
        "Execution completed successfully",
        "Memory updated",
    ],
    "capability_type": "memory",
    "tool_id": "memory_tool",
}

record = engine.evaluate_trace(trace)

print()
print("TRACE EVALUATION")
print("-" * 60)
print(record)

print()
print("QUALITY SCORE")
print(record.quality_score)

print()
print("FAILURE ANALYSIS")
print(record.failure_analysis)

print()
print("=" * 60)
print("KNOWLEDGE REFLECTION")
print("=" * 60)

reflection = engine.reflect()

for key, value in reflection.items():
    print(f"{key}: {value}")

print()
print("SUMMARY")
print(engine.summary())