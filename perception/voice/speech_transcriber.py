from __future__ import annotations

from core.shared.types import JSONDict
from perception.voice.audio_frame import AudioFrame


class SpeechTranscriber:
    """Placeholder transcription scaffold compatible with future Whisper providers."""

    def __init__(self, *, provider: str = "placeholder") -> None:
        self._provider = provider

    def transcribe(self, frame: AudioFrame, *, transcript_hint: str | None = None) -> JSONDict:
        transcript = (transcript_hint or "").strip()
        confidence = 0.78 if transcript else 0.0
        return {
            "frame_id": frame.frame_id,
            "session_id": frame.session_id,
            "text": transcript,
            "confidence": confidence,
            "provider": self._provider,
            "metadata": {
                "duration_ms": frame.duration_ms,
                "sample_rate_hz": frame.sample_rate_hz,
            },
        }
