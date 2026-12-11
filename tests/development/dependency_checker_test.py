from tools.repository_intelligence.scanner import scan_repository
from tools.repository_intelligence.pipeline.pipeline import analyze
from tools.repository_intelligence.dependency_checker import (
    analyze_dependencies,
)

files = [
    analyze(path)
    for path in scan_repository()
]

dependency_map = analyze_dependencies(files)

print()

print("Python files:", len(dependency_map))

print()

count = 0

for path, imports in dependency_map.items():

    print(path)

    print("Imports:", imports)

    print()

    count += 1

    if count >= 10:
        break   