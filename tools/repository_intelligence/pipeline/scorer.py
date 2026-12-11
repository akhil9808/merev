"""
Repository Importance Scorer

Computes a deterministic importance score (0–100) for a repository file.
"""

from ..models import RepositoryFile


EXTENSION_SCORES = {
    ".py": 40,
    ".json": 20,
    ".yaml": 18,
    ".yml": 18,
    ".toml": 18,
    ".ini": 15,
    ".md": 10,
    ".txt": 5,
    ".png": 1,
    ".jpg": 1,
    ".jpeg": 1,
    ".svg": 1,
}


FOLDER_SCORES = {
    "core": 40,
    "api": 35,
    "server": 35,
    "providers": 30,
    "tools": 28,
    "config": 25,
    "docs": 8,
    "tests": 5,
    "sandbox": 0,
    "backups": 0,
}


NAME_RULES = {
    "kernel": 25,
    "boot": 20,
    "planner": 20,
    "memory": 18,
    "tool_registry": 18,
    "config": 10,
    "test": -20,
    "backup": -30,
}


def _extension_score(ext: str) -> int:
    return EXTENSION_SCORES.get(ext, 0)


def _folder_score(path: str) -> int:

    path = path.lower()

    for folder, score in FOLDER_SCORES.items():
        if folder in path:
            return score

    return 0


def _name_score(name: str) -> int:

    score = 0

    lower = name.lower()

    for keyword, value in NAME_RULES.items():

        if keyword in lower:
            score += value

    return score


def _size_score(size: int) -> int:

    if size > 1_000_000:
        return 20

    if size > 500_000:
        return 15

    if size > 100_000:
        return 10

    return 0


def score(repository_file: RepositoryFile) -> int:
    """
    Return importance score from 0 to 100.
    """

    metadata = repository_file.metadata

    total = 0

    total += _extension_score(metadata.extension)

    total += _folder_score(metadata.relative_path)

    total += _name_score(metadata.relative_path)

    total += _size_score(metadata.size)

    return min(total, 100)