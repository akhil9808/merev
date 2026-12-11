from tools.repository_intelligence.scanner import scan_repository
from tools.repository_intelligence.config import ROOT

files = scan_repository()

print()
print("Files:", len(files))
print()

for file in files[:20]:
    print(file.relative_to(ROOT))
