from perception.text.intent_classifier import IntentClassifier


def test_intent_classifier_detects_application_launch() -> None:
    classifier = IntentClassifier()

    intent_type, confidence, _ = classifier.classify("open application chrome")

    assert intent_type == "application.launch"
    assert confidence >= 0.78


def test_intent_classifier_detects_system_performance() -> None:
    classifier = IntentClassifier()

    intent_type, confidence, tags = classifier.classify("my laptop is slow and cpu is high")

    assert intent_type == "system.performance"
    assert confidence >= 0.76
    assert "performance" in tags


def test_intent_classifier_fallback_for_unknown_text() -> None:
    classifier = IntentClassifier()

    intent_type, confidence, tags = classifier.classify("blorb snarf")

    assert intent_type == "conversational.general"
    assert confidence == 0.35
    assert tags == ("fallback",)


def test_intent_classifier_prefers_conversation_for_explanatory_question() -> None:
    classifier = IntentClassifier()

    intent_type, confidence, tags = classifier.classify("explain RAM in simple words")

    assert intent_type == "conversational.general"
    assert confidence >= 0.8
    assert "conversation" in tags
