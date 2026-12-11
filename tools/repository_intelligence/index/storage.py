"""
Repository Storage

Loads generated repository intelligence.
"""

from __future__ import annotations

import json

from pathlib import Path


GENERATED = Path(".ai/generated")

INVENTORY = GENERATED / "repository_inventory.json"

INDEX = GENERATED / "repository_index.json"


def load_inventory() -> dict:

    return json.loads(

        INVENTORY.read_text(

            encoding="utf-8",

        )

    )


def load_index() -> dict:

    return json.loads(

        INDEX.read_text(

            encoding="utf-8",

        )

    )