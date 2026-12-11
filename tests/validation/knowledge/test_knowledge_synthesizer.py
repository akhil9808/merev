from core.knowledge.knowledge_synthesizer import KnowledgeSynthesizer

synth = KnowledgeSynthesizer()

tests = [
    "OpenAI released a new Large Language Model.",
    "GitHub repository for Nexora AI.",
    "Artificial Intelligence uses embeddings and LLMs.",
    "Random unrelated sentence.",
]

print("=" * 60)
print("KNOWLEDGE SYNTHESIZER VALIDATION")
print("=" * 60)

for text in tests:

    print()
    print("-" * 60)
    print("INPUT")
    print(text)

    result = synth.synthesize(text)

    print()

    print("CONCEPTS")
    print(result["concepts"])

    print()

    print("DOMINANT")
    print(result["dominant_concepts"])

    print()

    print("OBSERVATIONS")
    print(result["observations"])

print()

print("SUMMARY")
print(synth.summary())