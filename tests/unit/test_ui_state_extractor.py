from perception.vision.screen_frame import ScreenFrame
from perception.vision.ui_state_extractor import UIStateExtractor


def test_ui_state_extraction() -> None:
    frame = ScreenFrame.create(
        resolution="1280x720",
        active_window="README.md - Notepad",
        image_reference="data/frames/x.png",
        extracted_text="Title\nBody",
    )

    context = UIStateExtractor().extract(frame)

    assert context.active_window_title == "README.md - Notepad"
    assert context.visible_application == "Notepad"
    assert len(context.visible_text_regions) == 2
