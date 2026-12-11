from core.memory.memory_query_engine import MemoryQueryEngine

print("=" * 60)
print("MEMORY QUERY ENGINE VALIDATION")
print("=" * 60)

engine = MemoryQueryEngine()

print()
print("Engine Created")
print(type(engine).__name__)

print()
print("Memory Summary")

summary = engine.summary()

print(summary)

print()

query = "test"

print(f"Searching for: {query}")

results = engine.search_text(query)

print()

print("Result Type")

print(type(results).__name__)

print()

print("Number of Results")

print(len(results))

print()

if results:

    print("First Result")

    print(results[0])

else:

    print("No matching records found.")

print()

print("VALIDATION COMPLETE")