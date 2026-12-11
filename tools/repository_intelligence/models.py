"""
Repository Intelligence Models
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class FileMetadata:
    """
    Pure filesystem metadata.
    """

    absolute_path: Path
    relative_path: str
    extension: str
    size: int
    modified_time: float


@dataclass(slots=True)
class FileAnalysis:
    """
    Information produced by analysis stages.
    """

    category: str
    importance: int = 0
    dependencies: list[str] | None = None
    tokens: list[str] | None = None 


@dataclass(slots=True)
class RepositoryFile:
    """
    Complete repository object.
    """

    metadata: FileMetadata
    analysis: FileAnalysis

from dataclasses import dataclass, field


@dataclass(slots=True)
class RepositoryStatistics:
    files_scanned: int
    python_files: int


@dataclass(slots=True)
class RepositoryReport:
    statistics: RepositoryStatistics
    duplicates: list = field(default_factory=list)
    dependency_map: dict = field(default_factory=dict)
    architecture_violations: list = field(default_factory=list)
    cleanup: dict = field(default_factory=dict)
    health_score: int = 100