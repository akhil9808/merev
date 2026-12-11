from core.memory.memory_pipeline import MemoryPipeline

pipeline = MemoryPipeline()

queries = [
    "bank statement",
    "passport",
    "flight ticket",
    "medical prescription",
]

for q in queries:

    print("\n===================")
    print("QUERY:", q)

    results = pipeline.search(q)

    for r in results[:3]:

        print(
            r.record.file_name,
            r.record.category,
            round(r.similarity, 3)
        )