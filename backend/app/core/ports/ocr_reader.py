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
    crop: bytes | None  # the image region the value was read from, for a second opinion
    box: Box | None = None  # where that region is on the photo, so the screen can show it next to the photo


class OcrReader(Protocol):
    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        """Return the fields found on the photo. Fields that were not found are simply absent."""
        ...
