"""What the reading worker does with one waiting photo.

1. OCR reads the stored copy of the photo (upright, without metadata). Each detected value becomes
   an OCR reading of the device.
2. When this was the device's last waiting photo, fields that still need review get one second
   opinion from the vision LLM: on the region OCR read the value from (best confidence), or, if OCR
   found nothing, on the photos one by one until the LLM reads a value.
3. Nothing is approved here. The device stays a draft until a person approves it.

The worker saves under the name READER, so the screen shows who made the change. People may change
the same order while OCR runs; the save then meets a newer version. The worker does not overwrite it:
it loads the order again and applies its readings to the current version (OCR itself is not repeated).
"""

from collections.abc import Callable
from uuid import UUID

from app.core.domain.entities import Device, Order, PhotoStatus
from app.core.domain.errors import ConcurrentModification
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, Reading, Source
from app.core.ports.ocr_reader import DetectedField, OcrReader
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.ports.vision_reader import VisionReader
from app.core.use_cases.common import get_order

READER = "OCR"  # recorded as the author of the changes the reading worker makes
SAVE_ATTEMPTS = 3
MAX_ERROR_LENGTH = 200


def change_as_reader(
    orders: OrderRepository, order_no: str, change: Callable[[Order], bool], attempts: int = SAVE_ATTEMPTS
) -> bool:
    """Apply `change` to the current version of the order and save it as READER.

    `change` returns False when there is nothing (left) to do. If someone saved the order in between,
    the order is loaded again and the change applied once more, so nobody's change is overwritten.
    """
    for attempt in range(1, attempts + 1):
        order = get_order(orders, order_no)
        if not change(order):
            return False
        order.record_change(READER)
        try:
            orders.save(order)
            return True
        except ConcurrentModification:
            if attempt == attempts:
                raise
    return False  # not reached; keeps type checkers happy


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
        self._vision = vision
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
            device.finish_reading(photo_id)
            if self._vision is not None and not device.photos_being_read:
                self._ask_second_opinion(self._vision, device)
            return True

        return change_as_reader(self._orders, order_no, apply)

    @staticmethod
    def _ocr_reading(found: DetectedField, photo_id: UUID) -> Reading:
        return Reading(found.value, Source.OCR, photo_id, found.confidence, found.corrected, found.box)

    def _ask_second_opinion(self, vision: VisionReader, device: Device) -> None:
        for name in device.fields_needing_review:
            located = [r for r in device.fields[name].readings if r.source is Source.OCR and r.box and r.photo_id]
            if located:
                best = max(located, key=lambda reading: reading.confidence or 0.0)
                stored_name = device.photo(best.photo_id).stored_name
                candidates = [(best.photo_id, self._storage.crop(stored_name, best.box), best.box)]
            else:  # OCR found nothing for this field: show whole photos, the region is unknown
                candidates = [
                    (photo.id, self._storage.load(photo.stored_name), None)
                    for photo in device.photos
                    if photo.status is PhotoStatus.READ
                ]

            for photo_id, image, box in candidates:
                value = vision.read_field(image, device.spec.field(name))
                if value and value.strip():
                    reading = Reading(value.strip(), Source.LLM, photo_id, box=box)
                    device.add_reading(name, reading, threshold=self._threshold)
                    break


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
            return True

        return change_as_reader(self._orders, order_no, fail)
