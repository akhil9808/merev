from core.knowledge.knowledge_synthesizer import (
    KnowledgeSynthesizer
)

print(
    "STARTING KNOWLEDGE SYNTHESIS TEST"
)

synth = KnowledgeSynthesizer()

text = """
Akhil is building Nexora AI OS.

OpenAI research, GitHub repositories,
and LLM systems are being studied
to improve autonomous reasoning.

GitHub projects are helping
Nexora architecture development.
"""

result = synth.synthesize(
    text
)

print()
print("RESULT")
print(result)