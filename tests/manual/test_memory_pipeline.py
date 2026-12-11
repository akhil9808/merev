from pathlib import Path

from core.file_intelligence.analyzer import FileAnalyzer
from core.memory.memory_pipeline import MemoryPipeline


print("STARTING MEMORY PIPELINE TEST")

analyzer = FileAnalyzer()
pipeline = MemoryPipeline()

folder = Path("tests/datasets/test_pipeline")

for file in folder.iterdir():

    print("\n======================")
    print("FILE:", file.name)

    analysis = analyzer.analyze(str(file))

    print("CATEGORY:", analysis.category)

    result = pipeline.index_from_analysis(
        analysis
    )

    print(result.to_dict())

print("\nALL TESTS PASSED")