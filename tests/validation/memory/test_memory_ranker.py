from core.memory.memory_ranker import MemoryRanker

ranker = MemoryRanker()

memories = [
    {
        "score": 20,
        "category": "research",
        "summary": "OpenAI released a new Large Language Model.",
        "keywords": ["OpenAI", "LLM"],
        "tags": ["AI"],
    },
    {
        "score": 20,
        "category": "subtitle",
        "summary": "Subtitle file",
        "keywords": ["subtitle"],
        "tags": [],
    },
    {
        "score": 20,
        "category": "finance",
        "summary": "Quarterly financial report",
        "keywords": ["finance"],
        "tags": [],
    },
]

query = "OpenAI LLM"

results = ranker.rank(query, memories)

print("=" * 60)
print("MEMORY RANKER VALIDATION")
print("=" * 60)

for index, result in enumerate(results, start=1):
    print()
    print(f"Rank {index}")
    print("Category :", result["category"])
    print("Score    :", result["rank_score"])
    print("Matched  :", result["matched_concepts"])