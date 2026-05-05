import pytest

from memory.core.session_profile_memory import SessionProfileMemory
from memory.core.session_profile_suggestions import SessionProfileSuggestionService


def test_session_profile_memory_create_list_get_and_delete() -> None:
    memory = SessionProfileMemory()
    profile = memory.create_profile(
        name="coding profile",
        description="Prepare a coding session.",
        apps=[{"app_alias": "editor", "purpose": "Edit code later.", "requires_confirmation": True}],
        context_items=[{"type": "project_brief", "description": "Review project brief.", "parameters": {}}],
        tags=("coding",),
    )

    listed = memory.list_profiles()
    loaded = memory.get_profile(profile.profile_id)
    deleted = memory.delete_profile(profile.profile_id)

    assert len(listed) == 1
    assert loaded is not None
    assert loaded.apps[0].app_alias == "editor"
    assert deleted is True
    assert memory.get_profile(profile.profile_id) is None


def test_session_profile_memory_rejects_invalid_app_and_context_items() -> None:
    memory = SessionProfileMemory()

    with pytest.raises(ValueError):
        memory.create_profile(
            name="bad",
            description="bad",
            apps=[{"app_alias": "", "purpose": "Empty alias.", "requires_confirmation": True}],
            context_items=[{"type": "project_brief", "description": "Review.", "parameters": {}}],
        )

    with pytest.raises(ValueError):
        memory.create_profile(
            name="bad",
            description="bad",
            apps=[{"app_alias": "editor", "purpose": "Missing confirmation.", "requires_confirmation": False}],
            context_items=[{"type": "project_brief", "description": "Review.", "parameters": {}}],
        )

    with pytest.raises(ValueError):
        memory.create_profile(
            name="bad",
            description="bad",
            apps=[{"app_alias": "editor", "purpose": "Edit later.", "requires_confirmation": True}],
            context_items=[{"type": "project_brief", "description": "Review."}],
        )


def test_session_profile_suggestions_list_and_save() -> None:
    memory = SessionProfileMemory()
    service = SessionProfileSuggestionService(memory)

    suggestions = service.list_suggestions()
    profile = service.save_suggestion("coding-session", name="Focus coding", project_id="project-1")

    assert len(suggestions) >= 3
    assert profile.name == "Focus coding"
    assert profile.associated_project_id == "project-1"
    assert profile.apps[0].requires_confirmation is True
