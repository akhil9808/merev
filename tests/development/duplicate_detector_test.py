from tools.repository_intelligence.scanner import (
    scan_repository,
)

from tools.repository_intelligence.pipeline.pipeline import (
    analyze,
)

from tools.repository_intelligence.duplicate_detector import (
    detect_duplicates,
)

files = [
    analyze(path)
    for path in scan_repository()
]

duplicates = detect_duplicates(files)

print()

print("Duplicate candidates:", len(duplicates))

print()

for file in duplicates:

    print(file.metadata.relative_path)