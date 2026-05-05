from core.events import EventBus
from perception.voice import VoiceInputManager


def test_audio_frame_creation() -> None:
    manager = VoiceInputManager(EventBus())
    session_id = manager.start_session()
    frame = manager.create_audio_frame(duration_ms=500)

    assert frame.session_id == session_id
    assert frame.duration_ms == 500
    assert frame.audio_reference.endswith(".wav")
