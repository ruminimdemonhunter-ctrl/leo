from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from core.events import Event, EventBus
from core.shared.enums import EventType
from core.shared.types import JSONDict
from perception.voice.audio_frame import AudioFrame
from perception.voice.speech_transcriber import SpeechTranscriber
from perception.voice.voice_context import VoiceContext


class VoiceInputManager:
    """Managed voice session lifecycle and placeholder transcription pipeline."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        transcriber: SpeechTranscriber | None = None,
        reference_directory: str = "data/audio_frames",
    ) -> None:
        self._event_bus = event_bus
        self._transcriber = transcriber or SpeechTranscriber()
        self._reference_directory = Path(reference_directory)
        self._reference_directory.mkdir(parents=True, exist_ok=True)
        self._active_session_id: str | None = None

    def start_session(self) -> str:
        self._active_session_id = str(uuid4())
        self._event_bus.dispatch(
            Event.create(
                source="perception.voice_input_manager",
                event_type=EventType.VOICE_SESSION_STARTED.value,
                payload={"session_id": self._active_session_id},
            )
        )
        return self._active_session_id

    def stop_session(self) -> None:
        self._active_session_id = None

    def create_audio_frame(
        self,
        *,
        duration_ms: int,
        sample_rate_hz: int = 16000,
        channels: int = 1,
        tags: tuple[str, ...] = (),
    ) -> AudioFrame:
        if self._active_session_id is None:
            raise RuntimeError("Voice session is not active")

        reference = str(self._reference_directory / f"audio_{uuid4()}.wav")
        return AudioFrame.create(
            session_id=self._active_session_id,
            duration_ms=duration_ms,
            sample_rate_hz=sample_rate_hz,
            channels=channels,
            audio_reference=reference,
            tags=tags,
        )

    def transcribe_frame(self, frame: AudioFrame, *, transcript_hint: str | None = None) -> VoiceContext:
        result = self._transcriber.transcribe(frame, transcript_hint=transcript_hint)
        context = VoiceContext.create(
            session_id=frame.session_id,
            transcript=str(result.get("text", "")),
            confidence=float(result.get("confidence", 0.0)),
            metadata={
                "provider": result.get("provider", "placeholder"),
                "frame_id": frame.frame_id,
                "transcription_metadata": dict(result.get("metadata", {})),
            },
        )
        self._event_bus.dispatch(
            Event.create(
                source="perception.voice_input_manager",
                event_type=EventType.VOICE_TRANSCRIBED.value,
                payload={"voice_context": context.to_dict()},
            )
        )
        return context
