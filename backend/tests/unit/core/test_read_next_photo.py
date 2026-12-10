"""One turn of the reading worker, with in-memory fakes. All values are made up."""

from itertools import count
from uuid import uuid4

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import PhotoStatus
from app.core.domain.errors import PhotoNotFound
from app.core.ports.ocr_reader import DetectedField
from app.core.ports.reading_queue import ReadingJob
from app.core.use_cases.device_photos import AddDevicePhotos
from app.core.use_cases.manage_orders import AddDevice, AddPanel, CreateOrder
from app.core.use_cases.read_next_photo import ReadingResult, ReadNextPhoto
from app.core.use_cases.read_photo import FailPhotoReading, ReadPhoto
from tests.unit.core.fakes import FakeOcrReader, FakeReadingQueue, InMemoryOrderRepository, InMemoryPhotoStorage

ORDER_NO = "1234567890"
PHOTO = b"front-photo"


class BrokenOcr:
    def read(self, image, device_type):
        raise NotImplementedError("prediction crashed")


@pytest.fixture
def orders():
    return InMemoryOrderRepository()


@pytest.fixture
def storage():
    return InMemoryPhotoStorage()


def waiting_photo(orders, storage, attempt=1) -> ReadingJob:
    CreateOrder(orders).execute(ORDER_NO, user="tester")
    AddPanel(orders).execute(ORDER_NO, 1, user="tester")
    device_id = AddDevice(orders).execute(ORDER_NO, 1, DeviceType.CIRCUIT_BREAKER, user="tester")
    [photo_id] = AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, [PHOTO], user="tester")
    return ReadingJob(ORDER_NO, device_id, photo_id, attempt)


def worker(orders, storage, queue, ocr, max_attempts=3) -> ReadNextPhoto:
    ticks = count(start=0, step=2)  # every clock reading is 2 s after the previous one
    return ReadNextPhoto(
        queue, ReadPhoto(orders, storage, ocr), FailPhotoReading(orders), max_attempts, clock=lambda: next(ticks)
    )


def photo_of(orders, job):
    return orders.get(ORDER_NO).device(job.device_id).photo(job.photo_id)


def test_an_empty_queue_gives_nothing(orders, storage):
    assert worker(orders, storage, FakeReadingQueue(), FakeOcrReader({})).execute() is None


def test_a_photo_is_read_and_its_job_finished_with_the_time_it_took(orders, storage):
    job = waiting_photo(orders, storage)
    queue = FakeReadingQueue([job])
    ocr = FakeOcrReader({PHOTO: [DetectedField("in_rating", "1000A", 0.99, False, None)]})

    outcome = worker(orders, storage, queue, ocr).execute()

    assert (outcome.result, outcome.seconds) == (ReadingResult.READ, 2)
    assert queue.finished == [job]
    assert photo_of(orders, job).status is PhotoStatus.READ


def test_a_failed_try_puts_the_photo_back(orders, storage):
    job = waiting_photo(orders, storage, attempt=1)
    queue = FakeReadingQueue([job])

    outcome = worker(orders, storage, queue, BrokenOcr()).execute()

    assert outcome.result is ReadingResult.RETRY
    assert queue.released == [(job, "NotImplementedError: prediction crashed")]
    assert queue.finished == []
    assert photo_of(orders, job).status is PhotoStatus.PENDING


def test_the_last_failed_try_marks_the_photo_failed(orders, storage):
    job = waiting_photo(orders, storage, attempt=3)
    queue = FakeReadingQueue([job])

    outcome = worker(orders, storage, queue, BrokenOcr(), max_attempts=3).execute()

    assert outcome.result is ReadingResult.FAILED
    assert queue.finished == [job]
    photo = photo_of(orders, job)
    assert (photo.status, photo.error) == (PhotoStatus.FAILED, "NotImplementedError: prediction crashed")


def test_a_missing_file_fails_at_once_since_trying_again_cannot_help(orders, storage):
    job = waiting_photo(orders, storage, attempt=1)
    def missing(name):
        raise PhotoNotFound(name)  # someone removed the file from the disk

    storage.load = missing
    queue = FakeReadingQueue([job])

    outcome = worker(orders, storage, queue, FakeOcrReader({})).execute()

    assert outcome.result is ReadingResult.FAILED
    assert photo_of(orders, job).status is PhotoStatus.FAILED


def test_a_job_for_an_order_that_is_gone_is_dropped(orders, storage):
    job = ReadingJob("9999999999", uuid4(), uuid4(), 1)
    queue = FakeReadingQueue([job])

    outcome = worker(orders, storage, queue, FakeOcrReader({})).execute()

    assert outcome.result is ReadingResult.SKIPPED
    assert queue.finished == [job]


def test_a_photo_already_read_is_skipped(orders, storage):
    job = waiting_photo(orders, storage)
    queue = FakeReadingQueue([job, job])  # e.g. taken again after a lease ran out
    reader = worker(orders, storage, queue, FakeOcrReader({}))

    reader.execute()
    outcome = reader.execute()

    assert outcome.result is ReadingResult.SKIPPED
    assert queue.finished == [job, job]
