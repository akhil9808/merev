from core.learning.knowledge_ingestor import (
    KnowledgeIngestor
)

from core.runtime.runtime_brain import (
    RuntimeBrain
)

print(
    "STARTING KNOWLEDGE INGESTION TEST"
)

ingestor = KnowledgeIngestor()

# ---------------------------------------------------------
# GITHUB
# ---------------------------------------------------------

github_result = ingestor.ingest_github(
    "https://github.com/langchain-ai/langchain"
)

print()
print("GITHUB RESULT")
print(github_result)

# ---------------------------------------------------------
# YOUTUBE
# ---------------------------------------------------------

youtube_result = ingestor.ingest_youtube(
    "https://www.youtube.com/watch?v=aircAruvnKk"
)

print()
print("YOUTUBE RESULT")
print(youtube_result)

# ---------------------------------------------------------
# WEB
# ---------------------------------------------------------

web_result = ingestor.ingest_url(
    "https://en.wikipedia.org/wiki/Artificial_intelligence"
)

print()
print("WEB RESULT")
print(web_result)

# ---------------------------------------------------------
# RUNTIME BRAIN
# ---------------------------------------------------------

brain = RuntimeBrain()

result = brain.think(
    query="AI architecture",
    limit=5,
)

print()
print("BRAIN RESULT")
print(result)