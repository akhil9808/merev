"""
Repository Index Builder

Creates an inverted search index from the repository inventory.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


INVENTORY = Path(".ai/generated/repository_inventory.json")
OUTPUT = Path(".ai/generated/repository_index.json")


def build_index() -> None:
    """
    Build an inverted index.

    token
        ↓
    list[file paths]
    """

    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))

    index: dict[str, list[str]] = defaultdict(list)

    for file in inventory["files"]:

        path = file["path"]

        for token in file.get("tokens", []):

            index[token].append(path)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT.write_text(
        json.dumps(
            dict(sorted(index.items())),
            indent=2,
        ),
        encoding="utf-8",
    )

    print()

    print("Repository index written.")

    print(OUTPUT)


if __name__ == "__main__":
    build_index()   