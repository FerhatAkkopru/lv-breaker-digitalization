"""Port: reads the fields of a device from one photo."""

from dataclasses import dataclass
from typing import Protocol

from app.core.domain.device_types import DeviceType
from app.core.domain.fields import Box


@dataclass(frozen=True)
class DetectedField:
    name: str  # a field name from the device type spec, e.g. "id_no"
    value: str
    confidence: float
    corrected: bool  # characters were changed to fit the format (O -> 0 etc.)
    box: Box | None = None  # the region of the photo it was read from: cut out for the screen and the LLM
    turn: int = 0  # quarter turns clockwise that make the region's text upright (a label photographed sideways)


class OcrReader(Protocol):
    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        """Return the fields found on the photo. Fields that were not found are simply absent."""
        ...


class PanelLabelReader(Protocol):
    def read_panel_label(self, image: bytes) -> list[DetectedField]:
        """Return the order number ("order_no") and the panel number ("panel_number") found on the photo of a
        panel's label; either is absent when it was not found."""
        ...
