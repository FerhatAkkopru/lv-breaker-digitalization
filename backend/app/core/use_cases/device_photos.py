"""What a person does with the photos of a device: upload them, ask for a failed one to be read again,
or remove one (a photo of another device, a blurred one) together with what was read from it.

Uploading only stores the photos and marks them as waiting to be read; the answer comes back at once.
The reading itself (OCR, then the LLM where needed) is done by the reading worker (read_photo.py),
so a slow OCR never keeps the person, or anyone else using the system, waiting.
"""

import logging
from uuid import UUID, uuid4

from app.core.domain.entities import Device, Photo, PhotoStatus
from app.core.domain.errors import DeviceAlreadyApproved
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, FieldStatus
from app.core.domain.history import Action
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.use_cases.common import get_order

log = logging.getLogger(__name__)


class AddDevicePhotos:
    def __init__(self, orders: OrderRepository, storage: PhotoStorage):
        self._orders = orders
        self._storage = storage

    def execute(
        self,
        order_no: str,
        device_id: UUID,
        images: list[bytes],
        *,
        user: str,
        expected_version: int | None = None,
        turns: list[int] | None = None,
    ) -> list[UUID]:
        """Store the photos and queue them for reading; returns the new photo ids.

        turns: for each photo, how many quarters clockwise the person turned it on the screen, so a label
        photographed sideways is stored upright and read once (none: as taken).

        All or nothing: if one photo is refused or the order was changed meanwhile, the photos
        already written are deleted again, so no file is left without a record.
        """
        order = get_order(self._orders, order_no, expected_version)  # checked before anything is stored
        device = order.device(device_id)
        if device.is_approved:
            raise DeviceAlreadyApproved()

        stored: list[str] = []
        try:
            for upload, turn in zip(images, turns or [0] * len(images), strict=True):
                stored.append(self._storage.save(upload, turn))  # raises InvalidPhoto for anything not an image
            photos = [Photo(uuid4(), name, PhotoStatus.PENDING) for name in stored]
            for photo in photos:
                device.add_photo(photo)
            order.record(user, Action.PHOTOS_UPLOADED, device_id=device_id, detail=f"{len(photos)} photo(s)")
            self._orders.save(order)
        except Exception:
            for name in stored:
                self._storage.delete(name)
            raise
        return [photo.id for photo in photos]


class RetryPhotoReading:
    """A person asks for a photo the reader gave up on to be read again."""

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self, order_no: str, device_id: UUID, photo_id: UUID, *, user: str, expected_version: int | None = None
    ) -> None:
        order = get_order(self._orders, order_no, expected_version)
        device = order.device(device_id)
        device.retry_reading(photo_id)
        order.record(user, Action.PHOTO_RETRIED, device_id=device_id, detail=photo_label(device, photo_id))
        self._orders.save(order)


class RemovePhoto:
    """A person removes a photo from a device; the fields are decided again without its readings."""

    def __init__(self, orders: OrderRepository, storage: PhotoStorage, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD):
        self._orders = orders
        self._storage = storage
        self._threshold = threshold

    def execute(
        self, order_no: str, device_id: UUID, photo_id: UUID, *, user: str, expected_version: int | None = None
    ) -> None:
        order = get_order(self._orders, order_no, expected_version)
        device = order.device(device_id)
        detail = photo_label(device, photo_id)
        before = _confirmed(device)
        photo = device.remove_photo(photo_id, threshold=self._threshold)
        # a decision that rested on this photo alone goes back to a person; say which, so it can be found
        if undone := before - _confirmed(device):
            labels = [field.spec.label for name, field in device.fields.items() if name in undone]
            detail += f"; decision to check again: {', '.join(labels)}"
        order.record(user, Action.PHOTO_REMOVED, device_id=device_id, detail=detail)
        self._orders.save(order)
        # The record goes first: if deleting the file fails, a file without a record is left, never a
        # record pointing at a missing file. The file holds a label photo, so a failure is logged.
        try:
            self._storage.delete(photo.stored_name)
        except Exception:  # noqa: BLE001 - the removal itself is saved; only the file stays behind
            log.warning("could not delete the file of removed photo %s", photo_id)


def _confirmed(device: Device) -> set[str]:
    return {name for name, field in device.fields.items() if field.status is FieldStatus.CONFIRMED}


def photo_label(device: Device, photo_id: UUID) -> str:
    """"photo 2": the photo's number on the device page at this moment (it changes when one is removed)."""
    for index, photo in enumerate(device.photos):
        if photo.id == photo_id:
            return f"photo {index + 1}"
    return "a photo"
