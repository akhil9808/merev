"""
Repository Search Engine
"""

from __future__ import annotations

import json
from pathlib import Path


GENERATED = Path(".ai/generated")

INVENTORY = GENERATED / "repository_inventory.json"

INDEX = GENERATED / "repository_index.json"


def search(query: str) -> list[str]:
    """
    Search repository and rank by importance.
    """

    inventory = json.loads(
        INVENTORY.read_text(
            encoding="utf-8",
        )
    )

    index = json.loads(
        INDEX.read_text(
            encoding="utf-8",
        )
    )

    scores = {}

    for word in query.lower().split():

        for path in index.get(word, []):

            scores.setdefault(path, 0)

            scores[path] += 1

    lookup = {
        file["path"]: file
        for file in inventory["files"]
    }

    ranked = sorted(
        scores,
        key=lambda p: (
            lookup.get(p, {}).get("importance", 0),
            scores[p],
        ),
        reverse=True,
    )

    return ranked