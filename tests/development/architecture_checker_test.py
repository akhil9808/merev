from tools.repository_intelligence.scanner import scan_repository
from tools.repository_intelligence.pipeline.pipeline import analyze
from tools.repository_intelligence.dependency_checker import (
    analyze_dependencies,
)
from tools.repository_intelligence.architecture_checker import (
    check_architecture,
)

files = [
    analyze(path)
    for path in scan_repository()
]

dependency_map = analyze_dependencies(files)

violations = check_architecture(dependency_map)

print()

print("Python files:", len(dependency_map))
print("Architecture violations:", len(violations))
print()

if not violations:
    print("Repository passed architecture validation.")
else:

    for violation in violations:

        print("----------------------------------------")
        print("Source :", violation["source"])
        print("Import :", violation["import"])
        print("Rule   :", violation["rule"])