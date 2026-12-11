"""
Repository Cleanup Classifier

Purpose
-------
Classify repository findings into cleanup actions.

Responsibilities
----------------
✓ Classify duplicate candidates
✓ Recommend cleanup actions

Non Responsibilities
--------------------
✗ Delete files
✗ Move files
✗ Modify repository
"""

from __future__ import annotations


def classify_cleanup(duplicates) -> dict[str, list]:
    """
    Classify duplicate candidates.

    Returns
    -------
    {
        "KEEP": [],
        "ARCHIVE": [],
        "DELETE": [],
        "REVIEW": []
    }
    """

    result = {
        "KEEP": [],
        "ARCHIVE": [],
        "DELETE": [],
        "REVIEW": [],
    }

    for file in duplicates:

        path = str(file.metadata.relative_path).replace("\\", "/").lower()

        if "archive/legacy_repository" in path:
            result["KEEP"].append(file)

        elif (
            ".backup" in path
            or ".before_" in path
            or ".encoding_corrupted" in path
            or "_backup" in path
        ):
            result["ARCHIVE"].append(file)

        else:
            result["REVIEW"].append(file)

    return result