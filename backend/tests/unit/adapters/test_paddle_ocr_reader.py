"""PaddleOcrReader with a fake text recognizer, so no OCR model is needed. Values are made up."""

import cv2
import numpy as np
import pytest

from app.adapters.outbound.ocr.breaker_fields import Line
from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader
from app.core.domain.device_types import DeviceType
from app.core.domain.errors import InvalidPhoto


def photo(width=400, height=300) -> bytes:
    ok, encoded = cv2.imencode(".jpg", np.full((height, width, 3), 255, dtype=np.uint8))
    return encoded.tobytes()


class FakeRecognizer:
    def __init__(self, lines: list[Line]):
        self.lines = lines
        self.calls = 0

    def __call__(self, pixels: np.ndarray) -> list[Line]:
        self.calls += 1
        self.image_size = pixels.shape[1], pixels.shape[0]
        return self.lines


FRONT_LINES = [
    Line("ID-No.: OE/123456789012", 0.97, (20, 30, 300, 60)),
    Line("In max", 0.99, (20, 100, 90, 125)),
    Line("1000 A", 0.98, (100, 100, 170, 125)),
    Line("-QA1", 0.95, (250, 200, 300, 225)),
    Line("ABC01", 0.93, (240, 230, 320, 255)),  # dash missing: the rules add it
]


def test_fields_are_found_with_confidence_and_corrected_flag():
    reader = PaddleOcrReader(FakeRecognizer(FRONT_LINES))
    found = {f.name: f for f in reader.read(photo(), DeviceType.CIRCUIT_BREAKER)}

    assert set(found) == {"id_no", "in_rating", "yellow_label"}
    assert found["id_no"].value == "OE/123456789012"
    assert found["id_no"].confidence == 0.97
    assert found["in_rating"].value == "1000A"
    assert found["in_rating"].confidence == 0.98  # the weaker of the two boxes
    assert found["yellow_label"].value == "-QA1 / -ABC01"
    assert found["yellow_label"].corrected


def test_each_field_comes_with_a_crop_of_its_region_plus_padding():
    reader = PaddleOcrReader(FakeRecognizer(FRONT_LINES), crop_padding=8)
    found = {f.name: f for f in reader.read(photo(), DeviceType.CIRCUIT_BREAKER)}

    crop = cv2.imdecode(np.frombuffer(found["id_no"].crop, np.uint8), cv2.IMREAD_COLOR)
    assert crop.shape[:2] == (30 + 16, 280 + 16)  # box 280x30, 8 px padding on every side
    assert found["id_no"].box == (12, 22, 308, 68)  # the region the crop shows, so the screen can draw it


def test_crop_is_clipped_at_the_edge_of_the_photo():
    lines = [Line("OE/123456789012", 0.99, (0, 0, 120, 20))]
    found = PaddleOcrReader(FakeRecognizer(lines), crop_padding=8).read(photo(), DeviceType.CIRCUIT_BREAKER)

    crop = cv2.imdecode(np.frombuffer(found[0].crop, np.uint8), cv2.IMREAD_COLOR)
    assert crop.shape[:2] == (20 + 8, 120 + 8)  # no padding beyond the top-left corner
    assert found[0].box == (0, 0, 128, 28)


def test_photo_without_known_fields_returns_nothing():
    found = PaddleOcrReader(FakeRecognizer([Line("IEC 60947-2", 0.99, (0, 0, 100, 20))])).read(
        photo(), DeviceType.CIRCUIT_BREAKER
    )
    assert found == []


def test_recognizer_sees_the_decoded_photo():
    recognizer = FakeRecognizer([])
    PaddleOcrReader(recognizer).read(photo(640, 480), DeviceType.CIRCUIT_BREAKER)
    assert recognizer.calls == 1
    assert recognizer.image_size == (640, 480)


def test_bytes_that_are_not_an_image_are_rejected():
    with pytest.raises(InvalidPhoto):
        PaddleOcrReader(FakeRecognizer([])).read(b"not an image", DeviceType.CIRCUIT_BREAKER)


def test_device_types_without_rules_are_not_read():
    recognizer = FakeRecognizer(FRONT_LINES)
    reader = PaddleOcrReader(recognizer)
    # only the circuit breaker exists so far; a future type must not be read with breaker rules
    assert reader.read(photo(), "current_transformer") == []  # type: ignore[arg-type]
    assert recognizer.calls == 0


def test_warm_up_loads_the_models_once_and_reading_reuses_them():
    created = []

    def factory():
        created.append(FakeRecognizer(FRONT_LINES))
        return created[-1]

    reader = PaddleOcrReader(recognizer_factory=factory)
    reader.warm_up()
    reader.warm_up()
    reader.read(photo(), DeviceType.CIRCUIT_BREAKER)

    assert len(created) == 1
    assert created[0].calls == 2  # one test read at warm-up, one real photo


def test_warm_up_fails_when_the_models_cannot_read():
    class BrokenRecognizer:
        def __call__(self, pixels):
            raise NotImplementedError("prediction crashed")

    reader = PaddleOcrReader(recognizer_factory=BrokenRecognizer)
    with pytest.raises(NotImplementedError):
        reader.warm_up()


def test_without_warm_up_the_models_load_on_the_first_photo():
    created = []
    reader = PaddleOcrReader(recognizer_factory=lambda: created.append(FakeRecognizer([])) or created[-1])
    assert created == []
    reader.read(photo(), DeviceType.CIRCUIT_BREAKER)
    assert len(created) == 1
