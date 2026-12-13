"""PaddleOcrReader with a fake text recognizer, so no OCR model is needed. Values are made up."""

import sys
import types

import cv2
import numpy as np
import pytest

from app.adapters.outbound.ocr import field_rules
from app.adapters.outbound.ocr.breaker_fields import Line
from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader, PaddleTextRecognizer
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


def test_each_field_comes_with_its_region_plus_padding():
    reader = PaddleOcrReader(FakeRecognizer(FRONT_LINES), crop_padding=8)
    found = {f.name: f for f in reader.read(photo(), DeviceType.CIRCUIT_BREAKER)}

    assert found["id_no"].box == (12, 22, 308, 68)  # box 280x30, 8 px padding on every side


def test_the_region_is_clipped_at_the_edge_of_the_photo():
    lines = [Line("OE/123456789012", 0.99, (0, 0, 120, 20))]
    found = PaddleOcrReader(FakeRecognizer(lines), crop_padding=8).read(photo(), DeviceType.CIRCUIT_BREAKER)

    assert found[0].box == (0, 0, 128, 28)  # no padding beyond the top-left corner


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


def test_device_types_without_rules_are_not_read(monkeypatch):
    monkeypatch.setattr(field_rules, "EXTRACTORS", {})
    recognizer = FakeRecognizer(FRONT_LINES)
    reader = PaddleOcrReader(recognizer)

    assert reader.read(photo(), DeviceType.CIRCUIT_BREAKER) == []
    assert recognizer.calls == 0


class TurnedRecognizer:
    """Reads only noise while the label lies on its side; the serial number once the photo is turned."""

    def __init__(self):
        self.shapes = []

    def __call__(self, pixels: np.ndarray) -> list[Line]:
        self.shapes.append(pixels.shape[:2])
        if pixels.shape[0] > pixels.shape[1]:  # the 400x300 photo turned a quarter: 400 high, 300 wide
            return [Line("Seri No: 2026-123456", 0.98, (40, 100, 260, 130))]
        return [Line("LTER 7249", 0.6, (100, 20, 125, 200)), Line("N o 240", 0.6, (140, 30, 165, 220))]


def test_a_label_photographed_sideways_is_read_turned_and_cut_out_where_it_is():
    recognizer = TurnedRecognizer()
    reader = PaddleOcrReader(recognizer, crop_padding=0)

    found = {f.name: f for f in reader.read(photo(400, 300), DeviceType.VOLTAGE_TRANSFORMER)}

    serial = found["serial_no"]
    assert (serial.value, serial.turn) == ("2026-123456", 1)  # turned a quarter clockwise
    # on the 400x300 photo as stored: x from y on the turned one, y counted back from its x
    assert serial.box == (100, 300 - 260, 130, 300 - 40)
    assert recognizer.shapes[0] == (300, 400)


def test_an_upright_label_with_missing_fields_is_read_only_once():
    recognizer = FakeRecognizer(FRONT_LINES)  # a breaker's front: the MLFB is on its side, not missing text

    PaddleOcrReader(recognizer).read(photo(), DeviceType.CIRCUIT_BREAKER)

    assert recognizer.calls == 1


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


class RecordingPaddleOCR:
    """Stands in for paddleocr.PaddleOCR and keeps the options it was built with."""

    options: dict = {}

    def __init__(self, **options):
        RecordingPaddleOCR.options = options


def test_a_detection_size_is_passed_to_paddleocr_only_when_set(monkeypatch):
    fake = types.SimpleNamespace(PaddleOCR=RecordingPaddleOCR, TextRecognition=lambda **options: None)
    monkeypatch.setitem(sys.modules, "paddleocr", fake)

    PaddleTextRecognizer()
    assert "text_det_limit_side_len" not in RecordingPaddleOCR.options  # PaddleOCR's own default: full size
    PaddleTextRecognizer(detection_max_side=1280)
    assert RecordingPaddleOCR.options["text_det_limit_type"] == "max"
    assert RecordingPaddleOCR.options["text_det_limit_side_len"] == 1280


def test_a_panel_label_is_read_with_its_own_rules():
    lines = [Line("7024012345", 0.99, (10, 10, 200, 40)), Line("TEK H. PANO : 12", 0.98, (10, 60, 300, 90))]

    found = {f.name: f for f in PaddleOcrReader(FakeRecognizer(lines), crop_padding=0).read_panel_label(photo())}

    assert (found["order_no"].value, found["panel_number"].value) == ("7024012345", "12")
    assert found["panel_number"].box == (10, 60, 300, 90)



def turns_read(reader: PaddleOcrReader) -> list[int]:
    """Records the quarter turns the reader reads the photo at."""
    turns: list[int] = []
    read_turned = reader._read_turned

    def recording(pixels, extract, turn):
        turns.append(turn)
        return read_turned(pixels, extract, turn)

    reader._read_turned = recording
    return turns


class SidewaysPanelLabel:
    """A label on its side: the order number, a tall line, reads as the OCR turns tall lines itself; the
    one-digit panel number only once the whole photo is turned a quarter counter-clockwise."""

    def __call__(self, pixels: np.ndarray) -> list[Line]:
        if pixels.shape[0] > pixels.shape[1]:  # turned: 400 high, 300 wide
            return [Line("7024012345", 0.99, (20, 20, 200, 50)), Line("TEK H. PANO : 4", 0.95, (20, 60, 260, 90))]
        return [Line("7024012345", 0.99, (100, 20, 130, 220)), Line("TEK H. PANO", 0.9, (150, 20, 180, 200))]


def test_a_sideways_label_is_turned_the_way_its_tall_order_number_shows():
    reader = PaddleOcrReader(SidewaysPanelLabel(), crop_padding=0)
    turns = turns_read(reader)

    found = {f.name: f for f in reader.read_panel_label(photo(400, 300))}

    assert (found["panel_number"].value, found["panel_number"].turn) == ("4", 3)
    assert turns == [0, 3]  # not a quarter clockwise first


def test_an_upright_label_without_a_panel_number_is_read_once():
    recognizer = FakeRecognizer([Line("Order Number 7024012345", 0.99, (20, 20, 300, 50))])

    found = PaddleOcrReader(recognizer, crop_padding=0).read_panel_label(photo(400, 300))

    assert [f.name for f in found] == ["order_no"]
    assert recognizer.calls == 1


class LabelWithDoubtfulColon(FakeRecognizer):
    """The panel number's line comes back as "：3" with 0.79; its digits alone read as `alone`."""

    def __init__(self, *alone: tuple[str, float]):
        lines = [Line("7024012345", 1.0, (10, 10, 200, 40)), Line("TEK H. PANO", 0.99, (10, 60, 120, 90))]
        super().__init__([*lines, Line("：3", 0.79, (130, 60, 170, 90))])
        self.alone = list(alone)
        self.cuts: list[tuple[int, int]] = []

    def read_line(self, pixels: np.ndarray) -> tuple[str, float]:
        self.cuts.append(pixels.shape[:2])
        return self.alone.pop(0)


def panel_number(recognizer):
    found = PaddleOcrReader(recognizer, crop_padding=0).read_panel_label(photo())
    return next(f for f in found if f.name == "panel_number")


def test_the_panel_number_takes_the_confidence_of_its_digits_read_alone():
    recognizer = LabelWithDoubtfulColon(("3", 1.0))

    found = panel_number(recognizer)

    assert (found.value, found.confidence) == ("3", 1.0)
    assert len(recognizer.cuts) == 1


def test_a_cut_that_still_holds_the_colon_is_narrowed_once():
    recognizer = LabelWithDoubtfulColon((":3", 0.97), ("3", 0.99))

    assert panel_number(recognizer).confidence == 0.99
    assert recognizer.cuts[1][1] < recognizer.cuts[0][1]  # narrower


def test_digits_read_alone_as_another_number_leave_the_first_confidence():
    assert panel_number(LabelWithDoubtfulColon(("8", 0.99), ("8", 0.99))).confidence == 0.79


def marked_photo(width=400, height=300) -> bytes:
    """A white photo with a black top-left corner, to tell from the reader's side whether it is turned."""
    pixels = np.full((height, width, 3), 255, dtype=np.uint8)
    pixels[:20, :20] = 0
    return cv2.imencode(".png", pixels)[1].tobytes()


class UpsideDownLabel:
    """Reads nonsense while the photo is upside down; the serial number once it is turned half way."""

    def __init__(self):
        self.calls = 0

    def __call__(self, pixels: np.ndarray) -> list[Line]:
        self.calls += 1
        if pixels[0, 0, 0] > 128:  # the dark corner is not top left: as photographed, upside down
            return [
                Line("TT/Z9Z0-9Z0Z :oN ireS", 0.4, (100, 150, 300, 180)),
                Line("ɹǝɯɹoɟsuɐɹ┴", 0.3, (100, 200, 300, 230)),
            ]
        return [Line("Seri No: 2026-123456", 0.98, (100, 120, 300, 150))]


def test_an_upside_down_label_is_read_turned_half_way():
    recognizer = UpsideDownLabel()
    as_taken = cv2.rotate(cv2.imdecode(np.frombuffer(marked_photo(), np.uint8), cv2.IMREAD_COLOR), cv2.ROTATE_180)
    upside_down = cv2.imencode(".png", as_taken)[1]

    (serial,) = PaddleOcrReader(recognizer, crop_padding=0).read(upside_down.tobytes(), DeviceType.VOLTAGE_TRANSFORMER)

    assert (serial.value, serial.turn) == ("2026-123456", 2)
    assert serial.box == (400 - 300, 300 - 150, 400 - 100, 300 - 120)  # where it is on the photo as stored
    assert recognizer.calls == 2


def test_a_photo_that_reads_is_not_turned_half_way():
    recognizer = UpsideDownLabel()

    PaddleOcrReader(recognizer, crop_padding=0).read(marked_photo(), DeviceType.VOLTAGE_TRANSFORMER)

    assert recognizer.calls == 1
