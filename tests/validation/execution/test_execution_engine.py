from core.execution.execution_engine import ExecutionEngine

engine = ExecutionEngine()

improvements = [
    "Improve memory retrieval",
    "Optimize runtime performance",
    "Refactor concept mapper",
]

print("=" * 60)
print("EXECUTION ENGINE VALIDATION")
print("=" * 60)

result = engine.execute_improvements(improvements)

print()

print("RESULT COUNT")
print(len(result["results"]))

print()

for index, item in enumerate(result["results"], start=1):

    print("-" * 60)

    print("Result", index)

    for key, value in item.items():
        print(f"{key}: {value}")

print()

print("SUMMARY")
print(result["summary"])

print()

print("ENGINE SUMMARY")
print(engine.summary())