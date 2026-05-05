from __future__ import annotations

from core.shared.types import JSONDict
from perception.vision.screen_frame import ScreenFrame
from perception.vision.visual_context import VisualContext


class UIStateExtractor:
    """Extracts deterministic UI context descriptors from a captured screen frame."""

    def extract(self, frame: ScreenFrame) -> VisualContext:
        application = self._application_name(frame.active_window)
        text_regions = self._text_regions(frame.extracted_text)
        elements = self._element_descriptors(frame)

        return VisualContext.create(
            frame_id=frame.frame_id,
            active_window_title=frame.active_window,
            visible_application=application,
            visible_text_regions=text_regions,
            ui_elements=elements,
            metadata={"image_reference": frame.image_reference},
        )

    @staticmethod
    def _application_name(active_window: str | None) -> str | None:
        if not active_window:
            return None
        parts = [part.strip() for part in active_window.split("-") if part.strip()]
        if not parts:
            return None
        return parts[-1]

    @staticmethod
    def _text_regions(text: str) -> tuple[JSONDict, ...]:
        if not text:
            return ()

        return tuple(
            {"region_id": f"text_{index}", "text": line, "confidence": 0.7}
            for index, line in enumerate(text.split("\n"))
            if line.strip()
        )

    @staticmethod
    def _element_descriptors(frame: ScreenFrame) -> tuple[JSONDict, ...]:
        elements = list(frame.detected_elements)
        if not elements and frame.active_window:
            return (
                {
                    "element_type": "window",
                    "title": frame.active_window,
                    "descriptor": "active_window",
                },
            )
        return tuple(elements)
