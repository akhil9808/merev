"""
Repository Service

Public orchestration layer for Repository Intelligence.

Responsibilities
----------------
✓ Scan repository
✓ Execute repository pipeline
✓ Detect duplicate files
✓ Return structured analysis

Non-Responsibilities
--------------------
✗ Delete files
✗ Modify repository
✗ Commit changes
✗ Generate reports
"""

from __future__ import annotations

from .scanner import scan_repository
from .pipeline.pipeline import analyze
from .duplicate_detector import detect_duplicates


class RepositoryService:
    """
    Public entry point for Repository Intelligence.
    """

    def analyze(self) -> dict:

        files = [
            analyze(path)
            for path in scan_repository()
        ]

        duplicates = detect_duplicates(files)

        from .models import (
            RepositoryReport,
            RepositoryStatistics,
        )

        return RepositoryReport(
            statistics=RepositoryStatistics(
                files_scanned=len(files),
                python_files=sum(
                    1
                    for file in files
                    if file.metadata.absolute_path.suffix == ".py"
                ),
            ),
            duplicates=duplicates,
        )