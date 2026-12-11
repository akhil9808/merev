from pathlib import Path
from collections import Counter

counter = Counter()

for path in Path(".").rglob("*"):
    if path.is_file():
        parts = path.parts

        if len(parts) > 1:
            counter[parts[0]] += 1
        else:
            counter["ROOT"] += 1

print("\nTop folders by file count:\n")

for folder, count in counter.most_common(30):
    print(f"{folder:<30} {count}")