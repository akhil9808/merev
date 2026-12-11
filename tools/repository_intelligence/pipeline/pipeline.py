"""
Repository Analysis Pipeline
"""

from ..metadata import extract_metadata
from ..models import FileAnalysis, RepositoryFile
from .classifier import classify
from .scorer import score
from .dependency import build_dependencies
from .indexer import build_index


def analyze(path):
    """
    Execute the analysis pipeline.
    """

    metadata = extract_metadata(path)

    analysis = FileAnalysis(
        category=classify(path),
    )

    repository_file = RepositoryFile(
        metadata=metadata,
        analysis=analysis,
    )

    repository_file.analysis.importance = score(repository_file)
    repository_file.analysis.dependencies = build_dependencies(path)
    repository_file.analysis.tokens = build_index(repository_file)

    return repository_file