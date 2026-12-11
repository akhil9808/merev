from pprint import pprint

from core.episodic.episodic_engine import (
    EpisodicEngine
)


print(
    "STARTING EPISODIC ENGINE TEST"
)

engine = EpisodicEngine()

engine.clear()

engine.remember(
    title="Built Reflection Engine",
    description=(
        "Implemented reflective cognition "
        "for Nexora"
    ),
    concepts=[
        "reflection",
        "cognition",
        "AI Agent",
    ],
    outcome=(
        "Reflection cognition operational"
    ),
    importance="high",
)

engine.remember(
    title="Integrated LangChain Knowledge",
    description=(
        "GitHub ingestion pipeline "
        "successfully indexed LangChain"
    ),
    concepts=[
        "LangChain",
        "RAG",
        "LLM",
    ],
    outcome=(
        "Knowledge ingestion stabilized"
    ),
    importance="high",
)

print()
print("TIMELINE")
pprint(
    engine.timeline()
)

print()
print("REFLECTION")
pprint(
    engine.reflect()
)

print()
print("SUMMARY")
pprint(
    engine.summary()
)