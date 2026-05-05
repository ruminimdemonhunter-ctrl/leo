# Perception

Observation and understanding modules that publish structured events.

## System Monitor

`perception/system_monitor` provides machine-state awareness.

## Text Understanding

`perception/text` provides deterministic semantic request parsing.

## Vision Perception

`perception/vision` provides:

- `ScreenCaptureManager`
- `ScreenFrame`
- `OCRProcessor`
- `UIStateExtractor`
- `VisualContext`
- `PerceptionFusionEngine`

No UI automation or desktop control is implemented.

## Voice Perception

`perception/voice` provides:

- `VoiceInputManager`
- `AudioFrame`
- `SpeechTranscriber`
- `VoiceContext`

No always-listening mode is implemented.

Perception modules are observational only and do not execute actions.
