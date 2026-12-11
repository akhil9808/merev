from core.file_intelligence.ocr_engine import OCREngine

print("STARTING OCR TEST")

ocr = OCREngine()

print("OCR ENGINE READY")

files = [
    r"tests/datasets/test_pipeline/passport_scan.jpg",
    r"tests/datasets/test_pipeline/bank_statement.jpg",
    r"tests/datasets/test_pipeline/medical_prescription.jpg",
    r"tests/datasets/test_pipeline/flight_ticket.jpg"
]

for file in files:

    print("\n======================")
    print("FILE:", file)

    try:

        result = ocr.extract_text(file)

        print("SUCCESS")

        print(result.to_dict())

    except Exception as e:

        print("FAILED")

        print(str(e))