"""Warnings about a device as a whole. All values are made up."""

from uuid import uuid4

from app.core.domain.consistency import device_warnings
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Photo
from app.core.domain.fields import Reading, Source

MLFB = "3WA1110-3AE02-1AA0"


def device_with_photos(count: int) -> tuple[Device, list[Photo]]:
    device = Device(DeviceType.CIRCUIT_BREAKER)
    photos = [Photo(uuid4(), f"p{n}.jpg") for n in range(count)]
    for photo in photos:
        device.add_photo(photo)
    return device, photos


def codes(device: Device) -> list[str]:
    return [w.code for w in device_warnings(device)]


def test_different_ids_on_different_photos_suggest_a_photo_of_another_breaker():
    device, (p1, p2, p3) = device_with_photos(3)
    device.add_reading("id_no", Reading("OE/123456789012", Source.OCR, p1.id, 0.99))
    device.add_reading("id_no", Reading("OE/123456789012", Source.OCR, p2.id, 0.99))
    device.add_reading("id_no", Reading("OE/210987654321", Source.OCR, p3.id, 0.99))

    (warning,) = device_warnings(device)
    assert warning.code == "mixed_photos"
    assert "OE/123456789012 on photos 1, 2; OE/210987654321 on photo 3" in warning.message


def test_an_llm_answer_or_an_invalid_reading_does_not_count_as_another_breaker():
    device, (p1, p2) = device_with_photos(2)
    device.add_reading("id_no", Reading("OE/123456789012", Source.OCR, p1.id, 0.80))
    device.add_reading("id_no", Reading("OE/123456789013", Source.LLM, p1.id))
    device.add_reading("id_no", Reading("OE/1234567", Source.OCR, p2.id, 0.99))  # not a valid ID

    assert codes(device) == []


def test_an_approved_device_has_no_warnings():
    device, (p1, p2) = device_with_photos(2)
    device.add_reading("id_no", Reading("OE/123456789012", Source.OCR, p1.id, 0.99))
    device.add_reading("id_no", Reading("OE/210987654321", Source.OCR, p2.id, 0.99))
    for name, value in {"mlfb": MLFB, "mlfb_options": None, "id_no": "OE/123456789012",
                        "in_rating": "1000A", "yellow_label": "-QA1 / -AB01"}.items():
        device.confirm_field(name, value, "ali")
    device.approve("ali")

    assert codes(device) == []
