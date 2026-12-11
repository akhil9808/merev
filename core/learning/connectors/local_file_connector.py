"""
Local File Connector

Converts local files into the raw dictionary format expected by
KnowledgeIngestor -> LearningPipeline -> ContentNormalizer.
"""

from pathlib import Path


class LocalFileConnector:
    """
    Reads local text-based files.

    Supported:
        - .md
        - .txt
        - .py
        - .json
        - .yaml
        - .yml
    """

    SUPPORTED_EXTENSIONS = {
        ".md",
        ".txt",
        ".py",
        ".json",
        ".yaml",
        ".yml",
    }

    DEFAULT_MAX_FILE_BYTES = 5_000_000

    def __init__(self, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES):
        self.max_file_bytes = max(1024, int(max_file_bytes))

    def fetch_file(self, path) -> dict:

        path = Path(path)

        if not path.exists():
            raise FileNotFoundError(path)

        if not path.is_file():
            raise ValueError(f"{path} is not a file")

        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file type: {extension}"
            )

        file_size = path.stat().st_size
        truncated = file_size > self.max_file_bytes
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(self.max_file_bytes)

        title = path.stem

        result = {
            "title": title,
            "body_text": text,
            "url": path.resolve().as_uri(),
            "domain": "local",
            "author": "Local File",
            "tags": [
                "local",
                extension.replace(".", ""),
            ],
            "language": "en",
            "truncated": truncated,
        }
        if truncated:
            result["truncation_reason"] = (
                f"File size {file_size} bytes exceeded limit {self.max_file_bytes} bytes"
            )
        return result

    def load(
        self,
        path,
    ):
        """
        Backwards compatibility.

        TODO:
            Remove after IMP-016 migration.
        """

        return self.fetch_file(path)