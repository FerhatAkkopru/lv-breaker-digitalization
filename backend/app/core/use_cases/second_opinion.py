"""The vision LLM's second opinion on the fields of a device that still need review.

Asked by the reading worker after a device's last photo, and by a person ("Ask again") when it could not
be had before. Only the region OCR read a value from is sent (the crop of the most confident OCR reading),
never a whole photo: a field OCR did not find at all has no region and goes to a person without one.

The LLM is asked outside any save, so a slow answer never holds the order; if someone saves in between,
only the answers are applied again, the LLM is not asked twice. A field a person decided meanwhile keeps
the decision. When the LLM cannot be asked, the reason is recorded on the device for the screen, and the
remaining fields are not tried: a service that is down for one field is down for the next.
"""

from uuid import UUID

from app.core.domain.entities import DeviceStatus, Order
from app.core.domain.errors import ConcurrentModification, DeviceAlreadyApproved, PhotosStillBeingRead
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, FieldStatus, Reading, Source
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.ports.vision_reader import VisionReader, VisionUnavailable
from app.core.use_cases.common import get_order
from app.core.use_cases.as_reader import change_as_reader


class AskSecondOpinion:
    def __init__(
        self,
        orders: OrderRepository,
        storage: PhotoStorage,
        vision: VisionReader,
        threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    ):
        self._orders = orders
        self._storage = storage
        self._vision = vision
        self._threshold = threshold

    def execute(
        self, order_no: str, device_id: UUID, *, by_person: bool = False, expected_version: int | None = None
    ) -> str | None:
        """Ask about every field that needs review and has no LLM reading yet.

        Returns why the LLM could not be asked, or None. From the worker, a device that is approved or
        still has photos waiting is skipped; a person asking about one gets the usual domain error.
        """
        device = get_order(self._orders, order_no, expected_version).device(device_id)
        if device.status is not DeviceStatus.DRAFT:
            if by_person:
                raise DeviceAlreadyApproved()
            return None
        if waiting := device.photos_being_read:
            if by_person:
                raise PhotosStillBeingRead(len(waiting))
            return None  # not the last photo: the others may still read these fields themselves

        answers: list[tuple[str, Reading]] = []
        failure: str | None = None
        for name in device.fields_needing_review:
            field = device.fields[name]
            located = [r for r in field.readings if r.source is Source.OCR and r.box and r.photo_id]
            if not located or field.has_reading_from(Source.LLM):
                continue  # nothing to cut out, or already asked
            best = max(located, key=lambda reading: reading.confidence or 0.0)
            try:
                crop = self._storage.crop(device.photo(best.photo_id).stored_name, best.box)
            except ValueError:
                continue  # the region is not on the photo; a person reads it
            try:
                value = (self._vision.read_field(crop, device.spec.field(name)) or "").strip()
            except VisionUnavailable as unavailable:
                failure = unavailable.reason
                break
            if value:
                answers.append((name, Reading(value, Source.LLM, best.photo_id, box=best.box)))

        if not answers and failure == device.second_opinion_error:
            return failure  # nothing new to save

        def apply(current: Order) -> bool:
            device = current.device(device_id)
            if device.status is not DeviceStatus.DRAFT:
                return False  # approved meanwhile: the person's decision stands
            changed = device.second_opinion_error != failure
            device.second_opinion_error = failure
            for name, reading in answers:
                field = device.fields[name]
                if field.status is FieldStatus.NEEDS_REVIEW and not field.has_reading_from(Source.LLM):
                    device.add_reading(name, reading, threshold=self._threshold)
                    changed = True
            return changed

        try:
            change_as_reader(self._orders, order_no, apply)
        except ConcurrentModification:
            pass  # the order keeps changing under us: the OCR readings are saved, try again later
        return failure

