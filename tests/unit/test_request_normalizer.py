from perception.text.request_normalizer import NormalizationRules, RequestNormalizer


def test_request_normalizer_applies_lowercase_whitespace_and_punctuation() -> None:
    normalizer = RequestNormalizer()
    normalized = normalizer.normalize("  OPEN   Chrome!!!   ")

    assert normalized == "open chrome!"


def test_request_normalizer_can_disable_lowercase() -> None:
    normalizer = RequestNormalizer(NormalizationRules(lowercase=False))
    normalized = normalizer.normalize("  Launch   VSCode  ")

    assert normalized == "Launch VSCode"
