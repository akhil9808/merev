"""
Document Extractor

Temporary implementation.

Learning comes later.
"""

from __future__ import annotations
from pathlib import Path

from core.acquisition.base_extractor import (
    BaseExtractor,
)

from core.acquisition.models import (
    ExtractionResult,
)

class DocumentExtractor(
    BaseExtractor
):

    @property
    def supported_extensions(self):

        return {

            ".pdf",

            ".txt",

            ".doc",

            ".docx",

            ".md",

            ".json",

            ".yaml",

            ".yml",

            ".csv",

            ".xml",

        }

    def extract(
        self,
        path,
    ):

        path = Path(path)

        stat = path.stat()

        return ExtractionResult(

            path=str(path),

            type="document",

            extension=path.suffix.lower(),

            size=stat.st_size,

            created=stat.st_ctime,

            modified=stat.st_mtime,
        )