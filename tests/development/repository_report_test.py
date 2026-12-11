from tools.repository_intelligence.repository_service import RepositoryService
from tools.repository_intelligence.scanner import scan_repository
from tools.repository_intelligence.pipeline.pipeline import analyze
from tools.repository_intelligence.dependency_checker import analyze_dependencies
from tools.repository_intelligence.architecture_checker import check_architecture
from tools.repository_intelligence.cleanup_classifier import classify_cleanup
from tools.repository_intelligence.health_score import calculate_health
from tools.repository_intelligence.report_generator import (
    generate_console_report,
)

service = RepositoryService()

report = service.analyze()

files = [
    analyze(path)
    for path in scan_repository()
]

dependency_map = analyze_dependencies(files)

violations = check_architecture(dependency_map)

cleanup = classify_cleanup(report.duplicates)

health = calculate_health(
    violations,
    cleanup,
)

generate_console_report(
    files_scanned=report.statistics.files_scanned,
    duplicates=report.duplicates,
    dependency_map=dependency_map,
    architecture_violations=violations,
    cleanup=cleanup,
    health_score=health,
)