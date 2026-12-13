"""What the reading worker does with one waiting photo.

1. OCR reads the stored copy of the photo (upright, without metadata). Each detected value becomes
   an OCR reading of the device.
2. When this was the device's last waiting photo, the fields that still need review get a second opinion
   from the vision LLM, on the crop of the region OCR read them from (second_opinion.py).
3. Nothing is approved here. The device stays a draft until a person approves it.

The worker saves under the name READER, so the screen shows who made the change. People may change
the same order while OCR runs; the save then meets a newer version. The worker does not overwrite it:
it loads the order again and applies its readings to the current version (OCR itself is not repeated).
"""

from uuid import UUID

from app.core.domain.entities import Order, PhotoStatus
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, Reading, Source
from app.core.domain.history import Action
from app.core.ports.ocr_reader import DetectedField, OcrReader
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.ports.vision_reader import VisionReader
from app.core.use_cases.as_reader import MAX_ERROR_LENGTH, READER, change_as_reader  # noqa: F401 - READER is used by callers
from app.core.use_cases.common import get_order
from app.core.use_cases.device_photos import photo_label
from app.core.use_cases.second_opinion import AskSecondOpinion, fields_to_ask

class ReadPhoto:
    def __init__(
        self,
        orders: OrderRepository,
        storage: PhotoStorage,
        ocr: OcrReader,
        vision: VisionReader | None = None,  # None: run without a second opinion
        threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    ):
        self._orders = orders
        self._storage = storage
        self._ocr = ocr
        self._second_opinion = AskSecondOpinion(orders, storage, vision, threshold) if vision else None
        self._threshold = threshold

    def execute(self, order_no: str, device_id: UUID, photo_id: UUID) -> bool:
        """Read one waiting photo; returns False if it was not waiting (already read, failed or retried)."""
        order = get_order(self._orders, order_no)
        device = order.device(device_id)
        photo = device.photo(photo_id)
        if photo.status is not PhotoStatus.PENDING:
            return False

        image = self._storage.load(photo.stored_name)
        detected = [d for d in self._ocr.read(image, device.device_type) if d.name in device.fields]

        def apply(current: Order) -> bool:
            device = current.device(device_id)
            if device.photo(photo_id).status is not PhotoStatus.PENDING:
                return False  # e.g. read by another worker after a lease ran out
            for found in detected:
                device.add_reading(found.name, self._ocr_reading(found, photo_id), threshold=self._threshold)
            label = photo_label(device, photo_id)
            device.finish_reading(photo_id)
            current.record(
                READER, Action.PHOTO_READ, device_id=device_id, detail=f"{label}: {len(detected)} value(s) found"
            )
            # The last photo: if the LLM will be asked, say so in the same save, so the screen keeps
            # looking until the answers arrive.
            device.second_opinion_pending = bool(
                self._second_opinion and not device.photos_being_read and fields_to_ask(device)
            )
            return True

        if not change_as_reader(self._orders, order_no, apply):
            return False
        if self._second_opinion is not None:
            self._second_opinion.execute(order_no, device_id)
        return True

    @staticmethod
    def _ocr_reading(found: DetectedField, photo_id: UUID) -> Reading:
        return Reading(found.value, Source.OCR, photo_id, found.confidence, found.corrected, found.box, found.turn)


class FailPhotoReading:
    """The worker gives up on a photo; the person sees why and can ask for another try."""

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, device_id: UUID, photo_id: UUID, error: str) -> bool:
        message = " ".join(error.split())[:MAX_ERROR_LENGTH] or "reading failed"

        def fail(current: Order) -> bool:
            device = current.device(device_id)
            if device.photo(photo_id).status is not PhotoStatus.PENDING:
                return False
            device.fail_reading(photo_id, message)
            label = photo_label(device, photo_id)
            current.record(READER, Action.PHOTO_FAILED, device_id=device_id, detail=f"{label}: {message}")
            return True

        return change_as_reader(self._orders, order_no, fail)
