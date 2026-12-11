from core.memory.memory_ranker import (
    MemoryRanker
)


print(
    "STARTING MEMORY RANKER TEST"
)

ranker = MemoryRanker()

sample_records = [
    {
        "score": 1.0,
        "file_name": "bank_statement.txt",
        "category": "finance",
        "summary": "Bank account details",
    },
    {
        "score": 1.0,
        "file_name": "main.py",
        "category": "code",
        "summary": "python source file",
    },
    {
        "score": 1.0,
        "file_name": "passport_scan.jpg",
        "category": "identity",
        "summary": "passport information",
    },
    {
        "score": 1.0,
        "file_name": "subtitle.srt",
        "category": "subtitle",
        "summary": "movie subtitle",
    },
]

print()
print("QUERY: BANK")

results = ranker.top_k(
    query="bank",
    records=sample_records,
)

for item in results:

    print(item)

print()
print("QUERY: PASSPORT")

results = ranker.top_k(
    query="passport",
    records=sample_records,
)

for item in results:

    print(item)

print()
print("SUMMARY")

print(
    ranker.summary()
)