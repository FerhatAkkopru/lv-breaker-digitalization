"""OcrReader with PaddleOCR.

Steps for one photo:
1. decode the image bytes into pixels,
2. let PaddleOCR find and read every text line (text, confidence, box),
3. find the breaker fields among those lines (breaker_fields.py),
4. cut out the region each value was read from, so the vision LLM can look at just that field.

PaddleOCR is created on first use, or at start-up through warm_up(): loading its models takes a few
seconds and, the very first time, downloads them (into PADDLE_PDX_CACHE_HOME). Unit tests pass
their own text recognizer instead.
"""

import threading
from collections.abc import Callable

import cv2
import numpy as np

from app.adapters.outbound.ocr.breaker_fields import Box, Line, extract_all
from app.core.domain.device_types import DeviceType
from app.core.domain.errors import InvalidPhoto
from app.core.ports.ocr_reader import DetectedField

TextRecognizer = Callable[[np.ndarray], list[Line]]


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
    ) -> None:
        from paddleocr import PaddleOCR  # heavy import, only when OCR really runs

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
        )

    def __call__(self, pixels: np.ndarray) -> list[Line]:
        prediction = self._ocr.predict(pixels)[0]
        return [
            Line(text=text, score=float(score), box=tuple(int(v) for v in box))
            for text, score, box in zip(prediction["rec_texts"], prediction["rec_scores"], prediction["rec_boxes"])
        ]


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

    def warm_up(self) -> None:
        """Load (and if needed download) the models now and read one test image with them.

        The test read makes a broken OCR setup fail at start-up, where the health check shows it,
        instead of on the first real photo. Loading alone is not enough: the models loaded fine in
        Docker while every prediction crashed (see enable_mkldnn above).
        """
        with self._lock:
            if self._recognizer is None:
                self._ensure_recognizer()(_test_image())

    def _ensure_recognizer(self) -> TextRecognizer:
        if self._recognizer is None:
            self._recognizer = self._recognizer_factory()
        return self._recognizer

    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        if device_type is not DeviceType.CIRCUIT_BREAKER:
            return []  # only breakers have extraction rules so far

        pixels = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)  # BGR, as PaddleOCR expects
        if pixels is None:
            raise InvalidPhoto("could not be decoded for OCR")

        with self._lock:
            lines = self._ensure_recognizer()(pixels)

        detected = []
        for name, extraction in extract_all(lines).items():
            if extraction is None:
                continue
            region = self._padded(pixels, extraction.box)
            detected.append(
                DetectedField(
                    name=name,
                    value=extraction.value,
                    confidence=extraction.score,
                    corrected=extraction.corrected,
                    crop=self._crop(pixels, region) if region else None,
                    box=region,  # the same region the crop shows
                )
            )
        return detected

    def _padded(self, pixels: np.ndarray, box: Box) -> Box | None:
        """The box plus padding, clipped to the photo; None if nothing is left."""
        height, width = pixels.shape[:2]
        pad = self._crop_padding
        x1, y1 = max(box[0] - pad, 0), max(box[1] - pad, 0)
        x2, y2 = min(box[2] + pad, width), min(box[3] + pad, height)
        return (x1, y1, x2, y2) if x2 > x1 and y2 > y1 else None

    @staticmethod
    def _crop(pixels: np.ndarray, region: Box) -> bytes | None:
        x1, y1, x2, y2 = region
        ok, encoded = cv2.imencode(".jpg", pixels[y1:y2, x1:x2])
        return encoded.tobytes() if ok else None
