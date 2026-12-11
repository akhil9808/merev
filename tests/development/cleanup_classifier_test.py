from tools.repository_intelligence.repository_service import RepositoryService
from tools.repository_intelligence.cleanup_classifier import classify_cleanup

service = RepositoryService()

report = service.analyze()

cleanup = classify_cleanup(report.duplicates)

print()

for category, items in cleanup.items():
    print(f"{category}: {len(items)}")

print()

for category, items in cleanup.items():

    if not items:
        continue

    print("=" * 50)
    print(category)
    print("=" * 50)

    for item in items:
        print(item.metadata.relative_path)
