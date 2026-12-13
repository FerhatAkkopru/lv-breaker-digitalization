"""Reading the order number and the panel number from a photo of a panel's label (brief, 3.1).

Nothing is stored: the values only fill in the form for a new order or panel, where a person checks them
before saving. Each value says whether it was read reliably, by the same rule as device fields (confidence
at least the threshold and no character changed to fit the format), so the screen can mark the others for a
person. A value that does not fit its format is not offered at all.
"""

from dataclasses import dataclass

from app.core.domain import formats
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD
from app.core.ports.ocr_reader import DetectedField, PanelLabelReader
from app.core.ports.photo_storage import PhotoStorage


@dataclass(frozen=True)
class LabelValue:
    value: str
    confidence: float
    corrected: bool  # characters were changed to fit the format (O -> 0 etc.)
    reliable: bool  # read reliably; otherwise a person must check it before it is saved


@dataclass(frozen=True)
class PanelLabel:
    order_no: LabelValue | None
    panel_number: LabelValue | None


class ReadPanelLabel:
    def __init__(
        self,
        reader: PanelLabelReader,
        storage: PhotoStorage,
        threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    ):
        self._reader = reader
        self._storage = storage
        self._threshold = threshold

    def execute(self, image: bytes, turn: int = 0) -> PanelLabel:
        """turn: quarter turns clockwise the person gave the photo on the screen, as for device photos."""
        upright = self._storage.cleaned(
            image, turn
        )  # checked and turned like a stored photo, but not kept
        found = {field.name: field for field in self._reader.read_panel_label(upright)}
        order_no = found.get("order_no")
        panel_number = found.get("panel_number")
        return PanelLabel(
            order_no=self._value(order_no)
            if order_no and formats.is_valid_order_number(order_no.value)
            else None,
            panel_number=self._value(panel_number)
            if panel_number and _is_panel_number(panel_number.value)
            else None,
        )

    def _value(self, field: DetectedField) -> LabelValue:
        reliable = field.confidence >= self._threshold and not field.corrected
        return LabelValue(field.value, field.confidence, field.corrected, reliable)


def _is_panel_number(value: str) -> bool:
    return value.isdigit() and 1 <= int(value) <= 999
