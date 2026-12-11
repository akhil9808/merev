"""
Nexora AI OS
IMP-021

Local Knowledge Scanner

Responsibilities
----------------
- Walk directories
- Ignore system folders
- Detect supported files
- Return file metadata

Learning is NOT performed here.
Extraction is NOT performed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


IGNORED_FOLDERS = {
    "windows",
    "program files",
    "program files (x86)",
    "appdata",
    "$recycle.bin",
    "system volume information",
    "node_modules",
    ".git",
    "__pycache__",
    "venv",
    ".venv",
    "temp",
}


@dataclass(slots=True)
class FileRecord:

    path: str
    extension: str
    size: int
    modified: float


class LocalScanner:

    def scan(
        self,
        root: str,
    ):

        root_path = Path(root)

        if not root_path.exists():
            raise FileNotFoundError(root)

        yield from self.scan_path(root_path)


    def scan_path(
        self,
        folder: Path,
    ):

        for file in self._walk(folder):

            stat = file.stat()

            yield FileRecord(
                path=str(file),
                extension=file.suffix.lower(),
                size=stat.st_size,
                modified=stat.st_mtime,
            )

    def _walk(
        self,
        folder: Path,
    ) -> Iterable[Path]:

        for item in folder.iterdir():

            self.files_seen += 1

            if item.is_dir():

                self.directories += 1

                if item.name.lower() in IGNORED_FOLDERS:
                    continue

                yield from self._walk(item)

                continue

            extractor = self._registry.get(
                item.suffix
            )

            if extractor is None:
                self.files_ignored += 1

                continue
            self.files_supported += 1
            yield item

    def __init__(self):

        from core.acquisition.factory import (
            ExtractorFactory,
        )

        self._registry = (
            ExtractorFactory.create()
        )
        self.files_seen = 0
        self.files_supported = 0
        self.files_ignored = 0
        self.directories = 0

    def stats(
        self,
    ):

        return {

            "files_seen": self.files_seen,

            "directories": self.directories,

            "supported": self.files_supported,

            "ignored": self.files_ignored,

        }