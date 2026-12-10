"""Upload photos of one device, read them with OCR and ask the LLM about what is still unclear.

1. Every photo is stored first. OCR reads the stored copy, not the upload: the storage turns it
   upright and removes metadata, and a sideways photo would be much harder to read.
   Each detected value becomes an OCR reading.
2. Fields that still need review get one second opinion from the vision LLM:
   on the best crop OCR found for that field, or, if OCR found nothing, on the photos
   one by one until the LLM reads a value.
3. Nothing is approved here. The device stays a draft until a person approves it.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.core.domain.entities import Device, Photo
from app.core.domain.errors import DeviceAlreadyApproved
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, Box, Reading, Source
from app.core.ports.ocr_reader import OcrReader
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.ports.vision_reader import VisionReader
from app.core.use_cases.common import get_order


@dataclass(frozen=True)
class _Crop:
    photo_id: UUID
    confidence: float
    image: bytes
    box: Box | None


class ReadDevicePhotos:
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

    def execute(
        self,
        order_no: str,
        device_id: UUID,
        images: list[bytes],
        *,
        user: str,
        expected_version: int | None = None,
    ) -> Device:
        order = get_order(self._orders, order_no, expected_version)  # checked before anything is stored
        device = order.device(device_id)
        if device.is_approved:  # check before storing anything
            raise DeviceAlreadyApproved()

        photos: list[tuple[Photo, bytes]] = []
        crops: dict[str, list[_Crop]] = {}
        for upload in images:
            stored_name = self._storage.save(upload)  # raises InvalidPhoto for anything that is not a valid image
            data = self._storage.load(stored_name)
            photo = Photo(uuid4(), stored_name)
            device.add_photo(photo)
            photos.append((photo, data))
            self._read_with_ocr(device, photo, data, crops)

        if self._vision is not None:
            self._ask_second_opinion(self._vision, device, photos, crops)

        order.record_change(user)
        self._orders.save(order)
        return device

    def _read_with_ocr(self, device: Device, photo: Photo, data: bytes, crops: dict[str, list[_Crop]]) -> None:
        for detected in self._ocr.read(data, device.device_type):
            if detected.name not in device.fields:
                continue  # the adapter returned a field this device type does not have
            reading = Reading(
                detected.value, Source.OCR, photo.id, detected.confidence, detected.corrected, detected.box
            )
            device.add_reading(detected.name, reading, threshold=self._threshold)
            if detected.crop:
                crops.setdefault(detected.name, []).append(_Crop(photo.id, detected.confidence, detected.crop, detected.box))

    def _ask_second_opinion(
        self, vision: VisionReader, device: Device, photos: list[tuple[Photo, bytes]], crops: dict[str, list[_Crop]]
    ) -> None:
        for name in device.fields_needing_review:
            if name in crops:
                best = max(crops[name], key=lambda crop: crop.confidence)
                candidates = [(best.photo_id, best.image, best.box)]
            else:
                candidates = [(photo.id, data, None) for photo, data in photos]  # whole photo: no box

            for photo_id, image, box in candidates:
                value = vision.read_field(image, device.spec.field(name))
                if value and value.strip():
                    reading = Reading(value.strip(), Source.LLM, photo_id, box=box)
                    device.add_reading(name, reading, threshold=self._threshold)
                    break
