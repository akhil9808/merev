from tools.repository_intelligence.repository_service import (
    RepositoryService,
)

service = RepositoryService()

report = service.analyze()

print()

print("Files scanned:", report.statistics.files_scanned)

print("Duplicate files:", len(report.duplicates))

print()

for file in report.duplicates:
    print(file.metadata.relative_path)
