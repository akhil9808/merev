from core.knowledge.concept_mapper import ConceptMapper

mapper = ConceptMapper()

tests = [
    ["OpenAI"],
    ["open ai"],
    ["openai"],
    ["LLM"],
    ["llms"],
    ["GitHub"],
    ["github.com"],
    ["YouTube"],
    ["youtube.com"],
    ["Artificial Intelligence"],
]

print("=" * 60)
print("CONCEPT MAPPER VALIDATION")
print("=" * 60)

for concepts in tests:

    print()
    print("-" * 60)

    print("INPUT")
    print(concepts)

    normalized = mapper.normalize_list(concepts)

    print()

    print("NORMALIZED")
    print(normalized)

    expanded = mapper.expand_concepts(normalized)

    print()

    print("EXPANDED")
    print(sorted(expanded))

print()

print("SUMMARY")

print(mapper.summary())