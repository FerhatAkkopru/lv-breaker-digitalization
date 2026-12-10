"""What a person does with the photos of a device: upload them and ask for a failed one to be read again.

Uploading only stores the photos and marks them as waiting to be read; the answer comes back at once.
The reading itself (OCR, then the LLM where needed) is done by the reading worker (read_photo.py),
so a slow OCR never keeps the person, or anyone else using the system, waiting.
"""

from uuid import UUID, uuid4

from app.core.domain.entities import Photo, PhotoStatus
from app.core.domain.errors import DeviceAlreadyApproved
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.use_cases.common import get_order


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
    ) -> list[UUID]:
        """Store the photos and queue them for reading; returns the new photo ids.

        All or nothing: if one photo is refused or the order was changed meanwhile, the photos
        already written are deleted again, so no file is left without a record.
        """
        order = get_order(self._orders, order_no, expected_version)  # checked before anything is stored
        device = order.device(device_id)
        if device.is_approved:
            raise DeviceAlreadyApproved()

        stored: list[str] = []
        try:
            for upload in images:
                stored.append(self._storage.save(upload))  # raises InvalidPhoto for anything that is not an image
            photos = [Photo(uuid4(), name, PhotoStatus.PENDING) for name in stored]
            for photo in photos:
                device.add_photo(photo)
            order.record_change(user)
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
        order.device(device_id).retry_reading(photo_id)
        order.record_change(user)
        self._orders.save(order)
