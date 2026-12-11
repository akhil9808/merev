"""
Repository Metadata Extractor
"""

from pathlib import Path

from .config import ROOT

from .models import FileMetadata


def extract_metadata(path: Path) -> FileMetadata:
    """
    Extract filesystem metadata.
    """

    stat = path.stat()

    return FileMetadata(
        absolute_path=path,
        relative_path=str(path.relative_to(ROOT)),
        extension=path.suffix.lower(),
        size=stat.st_size,
        modified_time=stat.st_mtime,
    )