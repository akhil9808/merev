from pathlib import Path

from core.file_intelligence.analyzer import FileAnalyzer
from core.file_intelligence.classifier import FileClassifier
from core.file_intelligence.organizer import FileOrganizer

print("STARTING FULL OCR PIPELINE TEST")

analyzer = FileAnalyzer()
classifier = FileClassifier()
organizer = FileOrganizer()

folder = Path("test_pipeline")

for file in folder.iterdir():

    print("\n========================")
    print("FILE:", file.name)

    analysis = analyzer.analyze(str(file))

    print("CATEGORY:", analysis.category)
    print("CONFIDENCE:", analysis.confidence)
    print("TITLE:", analysis.title)

    print("\nOCR/TEXT PREVIEW:")
    print(
        analysis.file_metadata.extracted_text[:300]
        if analysis.file_metadata
        else "NO METADATA"
    )

    decision = classifier.classify(analysis)

    print("\nACTION:", decision.action)
    print("TARGET:", decision.suggested_path)

    result = organizer.organize(
        decision,
        dry_run=True
    )

    print(result)