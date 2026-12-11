from tools.repository_intelligence.repository_service import RepositoryService
from tools.repository_intelligence.dependency_checker import analyze_dependencies
from tools.repository_intelligence.architecture_checker import check_architecture
from tools.repository_intelligence.cleanup_classifier import classify_cleanup
from tools.repository_intelligence.health_score import calculate_health

service = RepositoryService()

report = service.analyze()

dependency_map = analyze_dependencies(report.duplicates + [])

# Build full dependency map from repository
from tools.repository_intelligence.scanner import scan_repository
from tools.repository_intelligence.pipeline.pipeline import analyze

files = [analyze(path) for path in scan_repository()]
dependency_map = analyze_dependencies(files)

violations = check_architecture(dependency_map)
cleanup = classify_cleanup(report.duplicates)

health = calculate_health(
    violations,
    cleanup,
)

print()

print("Repository Health:", health)

print("Architecture Violations:", len(violations))
print("Archive Candidates:", len(cleanup["ARCHIVE"]))
print("Review Candidates:", len(cleanup["REVIEW"]))
