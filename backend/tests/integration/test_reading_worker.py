"""The reading worker wired as in main.py, against PostgreSQL and the disk. OCR is a stand-in."""

from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

from app.adapters.outbound.persistence.sql_order_repository import SqlOrderRepository
from app.adapters.outbound.storage.local_photo_storage import LocalPhotoStorage
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order, Photo, PhotoStatus
from app.core.ports.ocr_reader import DetectedField
from app.core.use_cases.read_next_photo import ReadingResult
from app.main import build_reading_worker
from app.settings import Settings
from tests.integration.conftest import TEST_DATABASE_URL

ORDER_NO = "1234567890"


class OcrStandIn:
    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        return [DetectedField("id_no", "OE/123456789012", 0.99, False, None, (10, 10, 120, 40))]


@pytest.fixture
def settings(engine, tmp_path) -> Settings:  # `engine` creates the tables in the test database
    return Settings.from_env({"DATABASE_URL": TEST_DATABASE_URL, "PHOTO_DIR": str(tmp_path)})


def test_a_queued_photo_is_read_and_its_readings_saved(settings, engine):
    buffer = BytesIO()
    Image.new("RGB", (200, 100), "white").save(buffer, format="JPEG")
    stored = LocalPhotoStorage(settings.photo_dir).save(buffer.getvalue())

    order = Order(ORDER_NO)
    device = Device(DeviceType.CIRCUIT_BREAKER)
    photo = Photo(uuid4(), stored, PhotoStatus.PENDING)
    device.add_photo(photo)
    order.add_panel(1).add_device(device)
    repository = SqlOrderRepository(engine)
    repository.save(order)

    worker = build_reading_worker(settings, ocr=OcrStandIn())
    outcome = worker.execute()

    assert outcome.result is ReadingResult.READ
    saved = repository.get(ORDER_NO)
    assert saved.device(device.id).photo(photo.id).status is PhotoStatus.READ
    assert saved.device(device.id).fields["id_no"].value == "OE/123456789012"
    assert saved.last_changed_by == "OCR"
    assert worker.execute() is None  # nothing left in the queue
