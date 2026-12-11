"""
Repository Context Builder
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.repository_intelligence.index.search import search

INVENTORY = ROOT / ".ai" / "generated" / "repository_inventory.json"
OUTPUT = ROOT / ".ai" / "generated" / "context.md"


def load_inventory():

    return json.loads(
        INVENTORY.read_text(
            encoding="utf-8",
        )
    )


def build_lookup():

    inventory = load_inventory()

    lookup = {}

    for file in inventory["files"]:

        lookup[file["path"]] = file

    return lookup


def build_context(query: str):

    lookup = build_lookup()

    matches = search(query)

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT.open(
        "w",
        encoding="utf-8",
    ) as f:

        f.write("# Repository Context\n\n")

        f.write(f"Query: {query}\n\n")

        f.write("=" * 80)

        f.write("\n\n")

        for path in matches[:20]:

            data = lookup.get(path)

            if data is None:
                continue

            f.write(path + "\n")

            f.write(f"Category: {data['category']}\n")

            f.write(f"Importance: {data['importance']}\n")

            if data.get("dependencies"):

                f.write("Dependencies:\n")

                for dep in data["dependencies"]:

                    f.write(f"  - {dep}\n")

            f.write("\n")

            f.write("-" * 80)

            f.write("\n\n")

    print()

    print("Context written.")

    print(OUTPUT)


def main():

    if len(sys.argv) < 2:

        print("Usage:")

        print()

        print("python -m tools.context_builder.context_builder memory planner")

        return

    build_context(

        " ".join(sys.argv[1:])

    )


if __name__ == "__main__":

    main()