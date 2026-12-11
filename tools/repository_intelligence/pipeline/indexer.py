"""
Repository Index Builder
"""

from pathlib import PurePosixPath

from ..models import RepositoryFile
from .tokenizer import tokenize


def build_index(repository_file: RepositoryFile) -> list[str]:
    """
    Build searchable tokens from the repository-relative path.
    """

    relative = PurePosixPath(repository_file.metadata.relative_path)

    return tokenize(relative)