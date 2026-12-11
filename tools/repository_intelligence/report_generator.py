"""
Repository Report Generator
"""

from __future__ import annotations


def generate_console_report(
    *,
    files_scanned: int,
    duplicates,
    dependency_map,
    architecture_violations,
    cleanup,
    health_score,
):

    print()
    print("=" * 60)
    print("NEXORA REPOSITORY REPORT")
    print("=" * 60)

    print()

    print(f"Files Scanned           : {files_scanned}")
    print(f"Python Files            : {len(dependency_map)}")
    print(f"Duplicate Candidates    : {len(duplicates)}")
    print(f"Architecture Violations : {len(architecture_violations)}")
    print(f"KEEP                    : {len(cleanup['KEEP'])}")
    print(f"ARCHIVE                 : {len(cleanup['ARCHIVE'])}")
    print(f"DELETE                  : {len(cleanup['DELETE'])}")
    print(f"REVIEW                  : {len(cleanup['REVIEW'])}")

    print()

    print(f"Repository Health Score : {health_score}/100")

    print()

    print("=" * 60)