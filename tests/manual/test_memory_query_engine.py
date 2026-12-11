from core.memory.memory_query_engine import (
    MemoryQueryEngine
)


print(
    "STARTING MEMORY QUERY TEST"
)

engine = MemoryQueryEngine()

print()
print("SEARCH: BANK")

results = engine.search_text(
    "bank"
)

for item in results:

    print(item)

print()
print("SEARCH: TRAVEL")

results = engine.search_text(
    "travel"
)

for item in results:

    print(item)

print()
print("CATEGORY: FINANCE")

results = engine.search_category(
    "finance"
)

for item in results:

    print(
        item.file_name,
        item.category
    )

print()
print("SUMMARY")

print(
    engine.summary()
)