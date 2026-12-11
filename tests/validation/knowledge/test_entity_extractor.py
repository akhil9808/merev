from core.knowledge.entity_extractor import EntityExtractor

extractor = EntityExtractor()

tests = [
    "subtitle",
    "Nexora",
    "ChatGPT",
    "vector database",
    "LLM agent using embeddings",
    "Contact me at test@example.com",
    "Visit https://openai.com",
    "Today's date is 25/07/2026",
]

print("=" * 60)
print("ENTITY EXTRACTOR VALIDATION")
print("=" * 60)

for text in tests:
    print()
    print("-" * 60)
    print("INPUT :", text)
    print("OUTPUT:")
    print(extractor.extract(text))