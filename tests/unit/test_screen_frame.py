from perception.vision.screen_frame import ScreenFrame


def test_screen_frame_serialization_roundtrip() -> None:
    frame = ScreenFrame.create(
        resolution="1920x1080",
        active_window="Editor - VS Code",
        image_reference="data/frames/f1.png",
        extracted_text="Hello",
        detected_elements=({"element": "window"},),
        tags=("screen",),
        metadata={"capture_mode": "metadata_only"},
    )

    restored = ScreenFrame.from_dict(frame.to_dict())

    assert restored == frame
