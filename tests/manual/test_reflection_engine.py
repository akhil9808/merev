from pprint import pprint

from core.session.session_memory import (
    SessionMemory
)

from core.reflection.reflection_engine import (
    ReflectionEngine
)


print(
    "STARTING REFLECTION ENGINE TEST"
)

memory = SessionMemory()

memory.clear()

memory.add_concepts([
    "AI Agent",
    "RAG",
    "AI Agent",
    "LangChain",
    "OpenAI",
    "embedding",
    "retrieval",
    "memory",
    "ontology",
    "Nexora",
    "cognition",
])

memory.add_thought(
    "Persistent cognition architecture research is increasing"
)

engine = ReflectionEngine()

result = engine.reflect()

print()
print("REFLECTION RESULT")
pprint(result)

print()
print("SUMMARY")
pprint(engine.summary())