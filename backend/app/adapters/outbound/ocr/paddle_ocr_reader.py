"""OcrReader with PaddleOCR.

Steps for one photo:
1. decode the image bytes into pixels,
2. let PaddleOCR find and read every text line (text, confidence, box),
3. find the fields of the device type among those lines (field_rules.py),
4. if fields are missing and most text stands on its side (a label photographed sideways), read the photo
   again turned a quarter both ways and keep the reading that found most,
5. note the region each value was read from (in the photo as stored) and how it must be turned to stand
   upright, so the screen and the vision LLM can look at just that field.

PaddleOCR is created on first use, or at start-up through warm_up(): loading its models takes a few
seconds and, the very first time, downloads them (into PADDLE_PDX_CACHE_HOME). Unit tests pass
their own text recognizer instead.
"""

import threading
from collections.abc import Callable
from dataclasses import replace

import cv2
import numpy as np

from app.adapters.outbound.ocr import field_rules, panel_label_fields
from app.adapters.outbound.ocr.label_text import Box, Extraction, Line
from app.core.domain.device_types import DEVICE_TYPES, DeviceType
from app.core.domain.errors import InvalidPhoto
from app.core.ports.ocr_reader import DetectedField

TextRecognizer = Callable[[np.ndarray], list[Line]]
Extract = Callable[[list[Line]], dict[str, Extraction | None]]  # the fields one set of rules finds among the lines


DEFAULT_DETECTION_MODEL = "PP-OCRv6_medium_det"  # the models measured in the experiment
DEFAULT_RECOGNITION_MODEL = "PP-OCRv6_medium_rec"


class PaddleTextRecognizer:
    """Reads every text line on an image with PaddleOCR.

    The models are chosen by name, so a newer PaddleOCR model can be tried by changing a setting;
    a model fine-tuned on our own labels can be used by giving its folder instead of a name.
    """

    def __init__(
        self,
        detection_model: str = DEFAULT_DETECTION_MODEL,
        recognition_model: str = DEFAULT_RECOGNITION_MODEL,
        recognition_model_dir: str | None = None,
        enable_mkldnn: bool = False,
        detection_max_side: int | None = None,
    ) -> None:
        from paddleocr import PaddleOCR  # heavy import, only when OCR really runs

        # PaddleOCR's own default scans the photo at full size, and detection is most of the time spent;
        # a cap on the longest side makes it faster, too small a cap loses small print (measured, README).
        size = {} if detection_max_side is None else {
            "text_det_limit_type": "max",
            "text_det_limit_side_len": detection_max_side,
        }

        self._ocr = PaddleOCR(
            text_detection_model_name=detection_model,
            text_recognition_model_name=recognition_model,
            text_recognition_model_dir=recognition_model_dir,
            use_doc_orientation_classify=False,  # photos are already upright (the storage applies EXIF)
            use_doc_unwarping=False,
            use_textline_orientation=False,
            # oneDNN speeds up CPU inference on x86, but PaddlePaddle 3.3.0 and 3.3.1 crash with it
            # ("ConvertPirAttribute2RuntimeAttribute not support", Paddle issue #77340; fixed on develop,
            # not released yet). Off by default; OCR_ENABLE_MKLDNN turns it back on once a fixed Paddle is used.
            enable_mkldnn=enable_mkldnn,
            **size,
        )
        # The same recognition model files again, on their own, to read one cut-out line (read_line): only
        # panel labels need it, so it is loaded on first use, and not at all in the reading worker.
        model = {"model_dir": recognition_model_dir} if recognition_model_dir else {}
        self._line_options = {"model_name": recognition_model, "enable_mkldnn": enable_mkldnn, **model}
        self._line = None

    def __call__(self, pixels: np.ndarray) -> list[Line]:
        prediction = self._ocr.predict(pixels)[0]
        return [
            Line(text=text, score=float(score), box=tuple(int(v) for v in box))
            for text, score, box in zip(prediction["rec_texts"], prediction["rec_scores"], prediction["rec_boxes"])
        ]

    def read_line(self, pixels: np.ndarray) -> tuple[str, float]:
        """The text of an image that holds one line, without looking for text first (a few ms)."""
        if self._line is None:
            from paddleocr import TextRecognition

            self._line = TextRecognition(**self._line_options)
        result = list(self._line.predict(pixels))[0]
        return result["rec_text"], float(result["rec_score"])


def _test_image() -> np.ndarray:
    """A small white image with one line of text, enough to run both detection and recognition."""
    image = np.full((80, 400, 3), 255, dtype=np.uint8)
    cv2.putText(image, "3WA1110-3AE02", (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    return image


class PaddleOcrReader:
    def __init__(
        self,
        recognizer: TextRecognizer | None = None,
        crop_padding: int = 8,
        *,
        recognizer_factory: Callable[[], TextRecognizer] = PaddleTextRecognizer,
    ):
        self._recognizer = recognizer
        self._recognizer_factory = recognizer_factory
        self._crop_padding = crop_padding
        self._lock = threading.Lock()  # one PaddleOCR instance is not safe to use from two threads at once

    def warm_up(self, single_lines: bool = False) -> None:
        """Load (and if needed download) the models now and read one test image with them.

        The test read makes a broken OCR setup fail at start-up, where the health check shows it,
        instead of on the first real photo. Loading alone is not enough: the models loaded fine in
        Docker while every prediction crashed (see enable_mkldnn above). single_lines: also load the
        recognition used alone on a cut-out line, as panel labels need (the API, not the worker).
        """
        with self._lock:
            if self._recognizer is None:
                self._ensure_recognizer()(_test_image())
            read_line = getattr(self._recognizer, "read_line", None)
            if single_lines and read_line is not None:
                read_line(_test_image())

    def _ensure_recognizer(self) -> TextRecognizer:
        if self._recognizer is None:
            self._recognizer = self._recognizer_factory()
        return self._recognizer

    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        if not field_rules.has_rules(device_type):
            return []  # nothing to look for: every field of this type goes to a person
        wanted = len(DEVICE_TYPES[device_type].fields)
        return self._read_fields(image, lambda lines: field_rules.extract(device_type, lines), wanted)

    def read_panel_label(self, image: bytes) -> list[DetectedField]:
        """The order number and the panel number on a panel's label (or the order number on a device).

        The panel number is read again on its own: see _read_digits_alone.
        """
        return self._read_fields(image, panel_label_fields.extract_panel_label, wanted=2, alone=("panel_number",))

    def _read_fields(
        self, image: bytes, extract: Extract, wanted: int, alone: tuple[str, ...] = ()
    ) -> list[DetectedField]:
        """With fewer than `wanted` fields found on a photo whose text lies on its side, the photo is read
        again turned a quarter: the way a field found already shows, else each way. A photo with text lying
        flat of which nothing at all reads is likely upside down: it is read once more turned half way."""
        pixels = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)  # BGR, as PaddleOCR expects
        if pixels is None:
            raise InvalidPhoto("could not be decoded for OCR")

        turn, lines, found = 0, *self._read_turned(pixels, extract, 0)
        if len(found) < wanted and _mostly_sideways(lines):
            for other in _turns_to_try(found):
                other_lines, other_found = self._read_turned(pixels, extract, other)
                if _better(other_found, found):
                    turn, found = other, other_found
                if len(found) == wanted:
                    break
        elif not found and _has_text(lines):
            # Upside down the lines still lie flat, so the photo does not look sideways, but they read as
            # nonsense. Only when nothing at all was found: a photo that reads costs nothing more.
            _, upside_down = self._read_turned(pixels, extract, 2)
            if upside_down:
                turn, found = 2, upside_down

        if alone:
            turned = pixels if turn == 0 else cv2.rotate(pixels, ROTATIONS[turn])
            for name in alone:
                if name in found:
                    found[name] = self._read_digits_alone(turned, found[name])

        height, width = pixels.shape[:2]
        detected = []
        for name, extraction in found.items():
            box = unturn_box(extraction.box, turn, width, height)
            detected.append(
                DetectedField(
                    name=name,
                    value=extraction.value,
                    confidence=extraction.score,
                    corrected=extraction.corrected,
                    box=self._padded(pixels, box),  # the storage cuts this region out for the screen and the LLM
                    turn=turn,  # and turns it this many quarters clockwise, so the text stands upright
                )
            )
        return detected

    def _read_digits_alone(self, pixels: np.ndarray, found: Extraction) -> Extraction:
        """Read a short number again from just its digits, to know how sure the OCR is of the number itself.

        The OCR gives one confidence for a whole line, and a short value shares its line with what comes
        before it: ": 3" was read as "：3" with 0.79, the colon in doubt, the 3 not (alone: 1.0). The value
        stands at the right end of its box, so the box is cut down to the width its digits take. The new
        confidence is kept only if the digits read alone are the same value; otherwise the first stays.
        """
        read_line = getattr(self._ensure_recognizer(), "read_line", None)
        if read_line is None or found.score >= 1.0:
            return found
        x1, y1, x2, y2 = found.box
        height, width = pixels.shape[:2]
        line_height = y2 - y1
        # a digit is about half as wide as its line is high; narrower on the second try, should the first
        # cut still hold part of the colon (then it reads ":1", not "1")
        for digit_width in (0.6, 0.45):
            left = max(x2 - int(digit_width * line_height * len(found.value)) - 6, x1, 0)
            cut = pixels[max(y1 - 4, 0) : min(y2 + 4, height), left : min(x2 + 6, width)]
            if cut.size == 0:
                break
            with self._lock:
                text, score = read_line(cut)
            if text.strip() == found.value:
                return replace(found, score=max(found.score, score))
        return found

    def _read_turned(self, pixels: np.ndarray, extract: Extract, turn: int) -> tuple[list[Line], dict]:
        turned = pixels if turn == 0 else cv2.rotate(pixels, ROTATIONS[turn])
        with self._lock:
            lines = self._ensure_recognizer()(turned)
        found = {name: x for name, x in extract(lines).items() if x is not None}
        return lines, found

    def _padded(self, pixels: np.ndarray, box: Box) -> Box | None:
        """The box plus padding, clipped to the photo; None if nothing is left."""
        height, width = pixels.shape[:2]
        pad = self._crop_padding
        x1, y1 = max(box[0] - pad, 0), max(box[1] - pad, 0)
        x2, y2 = min(box[2] + pad, width), min(box[3] + pad, height)
        return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None


ROTATIONS = {1: cv2.ROTATE_90_CLOCKWISE, 2: cv2.ROTATE_180, 3: cv2.ROTATE_90_COUNTERCLOCKWISE}


def _mostly_sideways(lines: list[Line]) -> bool:
    """Most lines with some text in them are taller than wide: the text runs up or down the photo."""
    texts = [line for line in lines if len(line.text.strip()) >= 4]
    sideways = [line for line in texts if line.box[3] - line.box[1] > 1.5 * (line.box[2] - line.box[0])]
    return bool(texts) and len(sideways) * 2 >= len(texts)


def _turns_to_try(found: dict) -> tuple[int, ...]:
    """Which quarter turns to read a sideways photo at again.

    PaddleOCR reads a line that is at least 1.5 times as tall as wide turned a quarter counter-clockwise.
    A field found in such a line therefore says the photo reads upright that way (turn 3), and the short
    values it missed (a one-digit panel number is not tall) are found by reading the photo turned so; one
    read instead of two. Otherwise both ways: a quarter clockwise, then counter-clockwise.
    """
    if any(_tall(x.box) for x in found.values()):
        return (3,)
    return (1, 3)


def _tall(box: Box) -> bool:
    return box[3] - box[1] >= 1.5 * (box[2] - box[0])


def _has_text(lines: list[Line]) -> bool:
    """Some lines with a few characters: a label, not a photo without any text."""
    return sum(len(line.text.strip()) >= 4 for line in lines) >= 2


def _better(found: dict, than: dict) -> bool:
    """More fields found, or as many with more confidence."""
    return (len(found), sum(x.score for x in found.values())) > (len(than), sum(x.score for x in than.values()))


def unturn_box(box: Box, turn: int, width: int, height: int) -> Box:
    """A box found on the photo turned `turn` quarters clockwise, as a box on the photo as it is stored."""
    x1, y1, x2, y2 = box
    if turn == 1:  # turned clockwise: x on the turned photo runs up the original, y runs left to right
        return (y1, height - x2, y2, height - x1)
    if turn == 3:  # turned counter-clockwise: x runs down the original, y runs right to left
        return (width - y2, x1, width - y1, x2)
    if turn == 2:
        return (width - x2, height - y2, width - x1, height - y1)
    return box
