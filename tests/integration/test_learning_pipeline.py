"""
Learning → Memory Integration Test

This script verifies that the complete learning pipeline
can be instantiated.

No production data is modified.
"""

from pathlib import Path
import traceback
import sys

ROOT = Path(__file__).resolve().parents[2]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

def print_header(title):

    print()

    print("=" * 70)

    print(title)

    print("=" * 70)


def test_imports():

    print_header("IMPORT TEST")

    try:

        from core.learning.knowledge_ingestor import KnowledgeIngestor

        print("✓ KnowledgeIngestor")

    except Exception:

        traceback.print_exc()

        return False

    try:

        from core.learning.learning_pipeline import LearningPipeline

        print("✓ LearningPipeline")

    except Exception:

        traceback.print_exc()

        return False

    try:

        from core.memory.memory_pipeline import MemoryPipeline

        print("✓ MemoryPipeline")

    except Exception:

        traceback.print_exc()

        return False

    try:

        from core.memory_hub import MemoryHub

        print("✓ MemoryHub")

    except Exception:

        traceback.print_exc()

        return False

    return True


def test_initialization():

    print_header("INITIALIZATION TEST")

    try:

        from core.learning.knowledge_ingestor import KnowledgeIngestor

        ingestor = KnowledgeIngestor()

        print("✓ KnowledgeIngestor created")

    except Exception:

        traceback.print_exc()

        return False

    try:

        from core.memory_hub import MemoryHub

        hub = MemoryHub()

        print("✓ MemoryHub created")

        print()

        print("Testing MemoryHub...")

        hub.store(
            "Nexora integration test",
            {
                "source": "integration-test"
            }
        )

        print("✓ Stored")

        results = hub.retrieve(
            "Nexora"
        )

        print()

        print(results)

    except Exception:

        traceback.print_exc()

        return False

    try:

        print()

        print("MemoryHub public methods:")

        public = [

            x

            for x in dir(hub)

            if not x.startswith("_")

        ]

        for item in sorted(public):

            print(" -", item)

    except Exception:

        traceback.print_exc()

        return False

    return True


def main():

    ok = test_imports()

    if ok:

        ok = test_initialization()

    print()

    print("=" * 70)

    if ok:

        print("PASS")

    else:

        print("FAIL")

    print("=" * 70)


if __name__ == "__main__":

    main()