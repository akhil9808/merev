from core.knowledge.memory_linker import (
    MemoryLinker
)

print(
    "STARTING MEMORY LINKER TEST"
)

linker = MemoryLinker()

text = """
OpenAI is building advanced AI systems.
open ai research is evolving quickly.

GitHub repositories help AI engineers.
github.com hosts many openai projects.

LLMs are transforming software systems.
"""

result = linker.link_text(
    text=text,
    source_name="ai_research",
)

print()
print("RESULT")
print(result)

print()
print("GRAPH")
print(
    linker.graph.summary()
)   