"""
Repository Intelligence Configuration

Contains only configuration constants.
No business logic belongs here.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

OUTPUT_DIRECTORY = ROOT / ".ai" / "generated"

OUTPUT_FILE = OUTPUT_DIRECTORY / "repository_inventory.json"

IGNORE_DIRECTORY_NAMES = {
    ".git",
    ".github",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "sandbox",
    "runtime",
    "outputs",
    "logs",
    "temp",
    "tmp",
    "external_modules",
    ".next",
    "coverage",
}

IGNORE_RELATIVE_PATHS = {
    ".ai/generated",
    ".aider.tags.cache.v4",
    "browser_profile",
    "conversations",
    "bash_events",
}

IGNORE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".log",
    ".tmp",
    ".cache",
}

IGNORE_FILES = {
    "Thumbs.db",
    "desktop.ini",
}

IMPORTANT_EXTENSIONS = {
    ".py",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
}