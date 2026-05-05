from perception.voice.audio_frame import AudioFrame
from perception.voice.speech_transcriber import SpeechTranscriber


def test_transcription_metadata_placeholder() -> None:
    frame = AudioFrame.create(
        session_id="s1",
        duration_ms=1000,
        sample_rate_hz=16000,
        channels=1,
        audio_reference="data/audio_frames/a.wav",
    )
    transcriber = SpeechTranscriber(provider="placeholder")

    result = transcriber.transcribe(frame, transcript_hint="hello leo")

    assert result["text"] == "hello leo"
    assert result["provider"] == "placeholder"
    assert result["metadata"]["duration_ms"] == 1000
