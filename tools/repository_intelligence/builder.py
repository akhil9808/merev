"""
Repository Builder
"""

import json
from datetime import datetime
from pathlib import Path

from .pipeline.pipeline import analyze
from .scanner import scan_repository

OUTPUT = Path(".ai/generated/repository_inventory.json")


def build_repository_inventory() -> None:

    files = []

    python_files = 0
    markdown_files = 0

    for path in scan_repository():

        repository_file = analyze(path)

        if repository_file.metadata.extension == ".py":
            python_files += 1

        if repository_file.metadata.extension == ".md":
            markdown_files += 1

        files.append(
            {
                "path": repository_file.metadata.relative_path,
                "extension": repository_file.metadata.extension,
                "size": repository_file.metadata.size,
                "modified": repository_file.metadata.modified_time,
                "category": repository_file.analysis.category,
                "importance": repository_file.analysis.importance,
                "tokens": repository_file.analysis.tokens,
            }
        )

    inventory = {
        "version": 1,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "statistics": {
            "total_files": len(files),
            "python_files": python_files,
            "markdown_files": markdown_files,
        },
        "files": files,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT.write_text(
        json.dumps(
            inventory,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print("Repository inventory written.")
    print(OUTPUT)


if __name__ == "__main__":
    build_repository_inventory()