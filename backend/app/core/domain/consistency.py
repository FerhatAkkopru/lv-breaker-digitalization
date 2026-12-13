"""Warnings about a device as a whole, beyond what each field's own rules can see.

They do not block anything: a person reads them and decides. They use only what was read from the photos.
So far: photos of more than one breaker, when OCR read different ID numbers (or MLFBs) on different photos,
e.g. because a photo of the neighbouring breaker was uploaded by mistake; removing that photo removes the
conflict.
"""

from dataclasses import dataclass

from app.core.domain.entities import Device, DeviceStatus
from app.core.domain.fields import Source


@dataclass(frozen=True)
class DeviceWarning:
    code: str  # mixed_photos
    message: str


def device_warnings(device: Device) -> list[DeviceWarning]:
    if device.status is DeviceStatus.APPROVED:
        return []  # a person has seen it all and decided
    return _mixed_photos(device)


def _mixed_photos(device: Device) -> list[DeviceWarning]:
    number = {photo.id: index + 1 for index, photo in enumerate(device.photos)}
    warnings = []
    for name in (spec.name for spec in device.spec.fields if spec.identity):
        field = device.fields[name]
        photos_by_value: dict[str, set[int]] = {}
        # OCR only: the LLM reads the same crop as OCR, so it never adds a photo of its own
        for reading in field.valid_readings:
            if reading.source is Source.OCR and reading.photo_id in number:
                photos_by_value.setdefault(reading.value, set()).add(number[reading.photo_id])
        if len(photos_by_value) > 1:
            where = "; ".join(
                f"{value} on {_photos(sorted(numbers))}"
                for value, numbers in sorted(photos_by_value.items(), key=lambda item: min(item[1]))
            )
            warnings.append(
                DeviceWarning(
                    "mixed_photos",
                    f"The photos may show more than one breaker: {field.spec.label} {where}. "
                    "Remove the photos of the other breaker.",
                )
            )
    return warnings


def _photos(numbers: list[int]) -> str:
    return ("photo " if len(numbers) == 1 else "photos ") + ", ".join(str(n) for n in numbers)
