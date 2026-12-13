"""Warnings about a device as a whole, beyond what each field's own rules can see.

They do not block anything: a person reads them and decides. Two are known so far:
- photos of more than one breaker: OCR read different ID numbers (or MLFBs) on different photos, e.g. when a
  photo of the neighbouring breaker was uploaded by mistake; removing that photo removes the conflict;
- a rated current that does not match the MLFB: the MLFB codes the rated current (3WA1110 -> 1000 A), so a
  label that says 2500A on a 3WA1110 means one of the two was read or typed wrongly.
"""

from dataclasses import dataclass

from app.core.domain import formats
from app.core.domain.entities import Device, DeviceStatus
from app.core.domain.fields import Source

IDENTITY_FIELDS = ("id_no", "mlfb")


@dataclass(frozen=True)
class DeviceWarning:
    code: str  # mixed_photos | rating_mismatch
    message: str


def device_warnings(device: Device) -> list[DeviceWarning]:
    if device.status is DeviceStatus.APPROVED:
        return []  # a person has seen it all and decided
    return [*_mixed_photos(device), *_rating_mismatch(device)]


def _mixed_photos(device: Device) -> list[DeviceWarning]:
    number = {photo.id: index + 1 for index, photo in enumerate(device.photos)}
    warnings = []
    for name in IDENTITY_FIELDS:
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


def _rating_mismatch(device: Device) -> list[DeviceWarning]:
    mlfb, rating = device.fields["mlfb"].value, device.fields["in_rating"].value
    if not mlfb or not rating or not formats.is_valid_in_rating(rating):
        return []
    expected = formats.rated_current_of_mlfb(mlfb)
    if expected is None or expected == int(rating[:-1]):
        return []
    return [
        DeviceWarning(
            "rating_mismatch",
            f"The rated current {rating} does not match the MLFB {mlfb}, which stands for {expected}A. "
            "Check both against the label.",
        )
    ]


def _photos(numbers: list[int]) -> str:
    return ("photo " if len(numbers) == 1 else "photos ") + ", ".join(str(n) for n in numbers)
