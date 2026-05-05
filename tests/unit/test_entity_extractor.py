from perception.text.entity_extractor import EntityExtractor


def test_entity_extractor_finds_application_file_target_and_numeric() -> None:
    extractor = EntityExtractor()

    entities = extractor.extract("open chrome and find report.pdf cpu at 85")
    values = {(entity.entity_type, entity.normalized_value) for entity in entities}

    assert ("application_name", "chrome") in values
    assert ("file_reference", "report.pdf") in values
    assert ("system_target", "cpu") in values
    assert ("numeric_value", "85") in values
