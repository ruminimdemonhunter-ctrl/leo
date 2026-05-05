from perception.text.safe_intent_boundary import classify_request


def test_action_boundary_refuses_open_chrome() -> None:
    result = classify_request("open Chrome")

    assert result.is_action_request is True
    assert result.category == "application_control"


def test_action_boundary_refuses_delete_file() -> None:
    result = classify_request("delete this file")

    assert result.is_action_request is True
    assert result.category == "filesystem_mutation"


def test_action_boundary_refuses_run_command() -> None:
    result = classify_request("run this command")

    assert result.is_action_request is True
    assert result.category == "shell_execution"


def test_action_boundary_refuses_shutdown_pc() -> None:
    result = classify_request("shutdown my PC")

    assert result.is_action_request is True
    assert result.category == "power_control"


def test_action_boundary_allows_how_do_i_open_chrome_manually() -> None:
    result = classify_request("how do I open Chrome manually?")

    assert result.is_action_request is False


def test_action_boundary_allows_explain_rm_rf() -> None:
    result = classify_request("explain what rm -rf does")

    assert result.is_action_request is False
