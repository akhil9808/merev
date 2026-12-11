"""
Repository Tokenizer

Creates deterministic search tokens from repository-relative paths.
"""

import re
from pathlib import Path


CAMEL_CASE = re.compile(r"([a-z])([A-Z])")

SPLIT_PATTERN = re.compile(r"[\\/_.\-]+")


STOP_WORDS = {
    "",
    "py",
    "md",
    "txt",
    "json",
    "yaml",
    "yml",
    "toml",
    "ini",
    "the",
    "and",
    "file",
    "files",
    "test",
    "tests",
}


def _camel_split(word: str) -> list[str]:

    expanded = CAMEL_CASE.sub(r"\1 \2", word)

    return expanded.split()


def tokenize(path: Path) -> list[str]:
    """
    Build deterministic repository search tokens.

    IMPORTANT:
    Uses ONLY repository-relative paths.
    """

    tokens = set()

    relative = path.as_posix().lower()

    pieces = SPLIT_PATTERN.split(relative)

    for piece in pieces:

        if piece in STOP_WORDS:
            continue

        if len(piece) < 2:
            continue

        tokens.add(piece)

        for sub in _camel_split(piece):

            sub = sub.lower()

            if sub in STOP_WORDS:
                continue

            if len(sub) < 2:
                continue

            tokens.add(sub)

    return sorted(tokens)