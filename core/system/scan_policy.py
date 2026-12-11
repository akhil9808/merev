import os
from typing import List, Optional


class ScanPolicy:

    def __init__(
        self,
        allowed_roots: Optional[List[str]] = None,
        allowed_extensions: Optional[List[str]] = None,
        excluded_directories: Optional[List[str]] = None,
        max_file_size_mb: int = 25,
    ):

        self.default_scan_path = os.path.join(
            "tests",
            "datasets",
            "test_pipeline"
        )

        self.allowed_roots = (
            allowed_roots
            or [
                self.default_scan_path
            ]
        )

        self.allowed_extensions = set(
            allowed_extensions
            or [
                ".txt",
                ".md",
                ".json",
                ".py",
                ".jpg",
                ".jpeg",
                ".png",
                ".srt",
            ]
        )

        self.excluded_directories = (
            excluded_directories
            or [
                "__pycache__",
                ".git",
                "node_modules",
                "venv",
                ".venv",
                "dist",
                "build",
            ]
        )

        self.max_file_size_mb = (
            max_file_size_mb
        )

    # ---------------------------------------------------------
    # SHOULD SCAN  (composite gate — called by SystemScanner)
    # ---------------------------------------------------------

    def should_scan(
        self,
        file_path: str,
    ) -> bool:
        """
        Return True only when the file passes ALL policy checks:
          - exists and is a regular file
          - extension is in allowed_extensions
          - file size is within max_file_size_mb
          - no path component is an excluded directory

        Checkpoint (already-scanned) logic is intentionally NOT here;
        it belongs to SystemScanner which owns runtime state.
        """

        if not os.path.exists(file_path):
            return False

        if os.path.isdir(file_path):
            return False

        if not self.is_allowed_extension(file_path):
            return False

        if not self.is_allowed_size(file_path):
            return False

        # Reject if any directory component in the path is excluded.
        # We check each part of the normalised path except the filename.
        normalised = os.path.normpath(file_path)
        parts = normalised.split(os.sep)

        for part in parts[:-1]:
            if self.is_excluded_directory(part):
                return False

        return True

    # ---------------------------------------------------------
    # IS ALLOWED ROOT
    # ---------------------------------------------------------

    def is_allowed_root(
        self,
        path: str,
    ) -> bool:

        abs_path = os.path.abspath(path)

        for root in self.allowed_roots:

            abs_root = os.path.abspath(root)

            if abs_path.startswith(abs_root):
                return True

        return False

    # ---------------------------------------------------------
    # IS EXCLUDED DIRECTORY
    # ---------------------------------------------------------

    def is_excluded_directory(
        self,
        directory_name: str,
    ) -> bool:

        return directory_name in self.excluded_directories

    # ---------------------------------------------------------
    # IS ALLOWED EXTENSION
    # ---------------------------------------------------------

    def is_allowed_extension(
        self,
        file_path: str,
    ) -> bool:

        ext = os.path.splitext(file_path)[1].lower()

        return ext in self.allowed_extensions

    # ---------------------------------------------------------
    # IS ALLOWED SIZE
    # ---------------------------------------------------------

    def is_allowed_size(
        self,
        file_path: str,
    ) -> bool:

        try:

            size_mb = (
                os.path.getsize(file_path)
                / 1024
                / 1024
            )

            return size_mb <= self.max_file_size_mb

        except Exception:

            return False

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    def summary(self) -> dict:

        return {
            "default_scan_path": (
                self.default_scan_path
            ),
            "allowed_roots": (
                self.allowed_roots
            ),
            "allowed_extensions": sorted(
                list(self.allowed_extensions)
            ),
            "excluded_directories": (
                self.excluded_directories
            ),
            "max_file_size_mb": (
                self.max_file_size_mb
            ),
        }