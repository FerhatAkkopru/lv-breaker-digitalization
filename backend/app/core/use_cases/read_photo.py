"""What the reading worker does with one waiting photo.

1. OCR reads the stored copy of the photo (upright, without metadata). Each detected value becomes
   an OCR reading of the device.
2. When this was the device's last waiting photo, each field that still needs review gets one second
   opinion from the vision LLM, on the region OCR read the value from (the most confident reading).
   Only that crop leaves the system, never a whole photo: a field OCR did not find at all has no region,
   so it goes to a person without a second opinion.
3. Nothing is approved here. The device stays a draft until a person approves it.

The LLM is asked after the OCR readings are saved and outside any save: a slow answer never holds the
order, and when someone saves in between only the answers are applied again, the LLM is not asked twice.
A field a person decided while the LLM was thinking keeps the person's decision.

The worker saves under the name READER, so the screen shows who made the change. People may change
the same order while OCR runs; the save then meets a newer version. The worker does not overwrite it:
it loads the order again and applies its readings to the current version (OCR itself is not repeated).
"""

from collections.abc import Callable
from uuid import UUID

from app.core.domain.entities import DeviceStatus, Order, PhotoStatus
from app.core.domain.errors import ConcurrentModification
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, FieldStatus, Reading, Source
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
            return True

        if not change_as_reader(self._orders, order_no, apply):
            return False
        if self._vision is not None:
            self._ask_second_opinion(self._vision, order_no, device_id)
        return True

    @staticmethod
    def _ocr_reading(found: DetectedField, photo_id: UUID) -> Reading:
        return Reading(found.value, Source.OCR, photo_id, found.confidence, found.corrected, found.box)

    def _ask_second_opinion(self, vision: VisionReader, order_no: str, device_id: UUID) -> None:
        device = get_order(self._orders, order_no).device(device_id)
        if device.status is not DeviceStatus.DRAFT or device.photos_being_read:
            return  # not the last photo: the others may still read these fields themselves

        answers: list[tuple[str, Reading]] = []
        for name in device.fields_needing_review:
            field = device.fields[name]
            located = [r for r in field.readings if r.source is Source.OCR and r.box and r.photo_id]
            if not located or field.has_reading_from(Source.LLM):
                continue  # nothing to cut out, or already asked (e.g. two workers finished together)
            best = max(located, key=lambda reading: reading.confidence or 0.0)
            try:
                crop = self._storage.crop(device.photo(best.photo_id).stored_name, best.box)
            except ValueError:
                continue  # the region is not on the photo; a person reads it
            value = (vision.read_field(crop, device.spec.field(name)) or "").strip()
            if value:
                answers.append((name, Reading(value, Source.LLM, best.photo_id, box=best.box)))
        if not answers:
            return

        def apply(current: Order) -> bool:
            device = current.device(device_id)
            if device.status is not DeviceStatus.DRAFT:
                return False  # approved meanwhile: the person's decision stands
            added = False
            for name, reading in answers:
                field = device.fields[name]
                if field.status is FieldStatus.NEEDS_REVIEW and not field.has_reading_from(Source.LLM):
                    device.add_reading(name, reading, threshold=self._threshold)
                    added = True
            return added

        try:
            change_as_reader(self._orders, order_no, apply)
        except ConcurrentModification:
            pass  # the order keeps changing under us: go without a second opinion, the OCR readings are saved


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
