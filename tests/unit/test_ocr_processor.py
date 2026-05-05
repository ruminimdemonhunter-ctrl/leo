from perception.vision.ocr_processor import OCRProcessor


def test_ocr_normalization() -> None:
    processor = OCRProcessor()
    result = processor.extract_text("  Hello   world\n\nLine  2   ")

    assert result["normalized_text"] == "Hello world\nLine 2"
    assert result["confidence"] > 0
