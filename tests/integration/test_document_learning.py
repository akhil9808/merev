"""
End-to-End Learning Test
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.learning.knowledge_ingestor import KnowledgeIngestor
from core.memory_hub import MemoryHub


def main():

    document = ROOT / "tests" / "documents" / "nexora_memory_test.md"

    print()

    print("Document:")

    print(document)

    print()

    ingestor = KnowledgeIngestor()

    print("Learning...")

    result = ingestor.ingest_local(
        document,
        force=True,
    )

    print(result)

    print()

    hub = MemoryHub()

    print("Searching...")

    print()

    print(
        hub.retrieve(
            "What is the project codename?"
        )
    )


if __name__ == "__main__":

    main()