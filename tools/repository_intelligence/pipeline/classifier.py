"""
Repository Classifier
"""

from pathlib import Path


CATEGORY_MAP = {
    ".py": "python",
    ".md": "documentation",
    ".json": "configuration",
    ".yaml": "configuration",
    ".yml": "configuration",
    ".toml": "configuration",
    ".ini": "configuration",
    ".txt": "text",
    ".png": "asset",
    ".jpg": "asset",
    ".jpeg": "asset",
    ".svg": "asset",
}


def classify(path: Path) -> str:
    """
    Classify a file using its extension.
    """

    return CATEGORY_MAP.get(path.suffix.lower(), "other")