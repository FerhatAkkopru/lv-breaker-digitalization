"""SqlReadingQueue against PostgreSQL. All values are made up."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update

from app.adapters.outbound.persistence.sql_order_repository import SqlOrderRepository
from app.adapters.outbound.persistence.sql_reading_queue import SqlReadingQueue
from app.adapters.outbound.persistence.tables import reading_jobs
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order, Photo, PhotoStatus

ORDER_NO = "1234567890"


@pytest.fixture
def repository(engine):
    return SqlOrderRepository(engine)


@pytest.fixture
def queue(engine):
    return SqlReadingQueue(engine)


def save_order_with_photos(repository, *statuses: PhotoStatus) -> tuple[Device, list[Photo]]:
    order = Order(ORDER_NO)
    device = Device(DeviceType.CIRCUIT_BREAKER)
    photos = [Photo(uuid4(), f"{uuid4().hex}.jpg", status) for status in statuses]
    for photo in photos:
        device.add_photo(photo)
    order.add_panel(1).add_device(device)
    repository.save(order)
    return device, photos


def test_photo_status_and_error_are_kept(repository):
    order = Order(ORDER_NO)
    device = Device(DeviceType.CIRCUIT_BREAKER)
    device.add_photo(Photo(uuid4(), "a.jpg", PhotoStatus.FAILED, "OCR crashed"))
    order.add_panel(1).add_device(device)
    repository.save(order)

    photo = repository.get(ORDER_NO).device(device.id).photos[0]
    assert (photo.status, photo.error) == (PhotoStatus.FAILED, "OCR crashed")


def test_a_waiting_photo_is_queued_and_taken(repository, queue):
    device, (photo,) = save_order_with_photos(repository, PhotoStatus.PENDING)

    job = queue.claim_next()

    assert (job.order_no, job.device_id, job.photo_id, job.attempt) == (ORDER_NO, device.id, photo.id, 1)
    assert queue.claim_next() is None  # it is taken; nothing else is waiting


def test_photos_already_read_or_failed_are_not_queued(repository, queue):
    save_order_with_photos(repository, PhotoStatus.READ, PhotoStatus.FAILED)
    assert queue.claim_next() is None


def test_each_waiting_photo_is_taken_in_turn(repository, queue):
    _, (first, second) = save_order_with_photos(repository, PhotoStatus.PENDING, PhotoStatus.PENDING)
    assert {queue.claim_next().photo_id, queue.claim_next().photo_id} == {first.id, second.id}


def test_two_workers_never_take_the_same_photo(repository, engine):
    _, photos = save_order_with_photos(repository, *[PhotoStatus.PENDING] * 6)
    workers = [SqlReadingQueue(engine) for _ in range(4)]

    with ThreadPoolExecutor(max_workers=4) as pool:
        taken = list(pool.map(lambda q: [q.claim_next() for _ in range(3)], workers))

    photo_ids = [job.photo_id for jobs in taken for job in jobs if job]
    assert sorted(photo_ids) == sorted(p.id for p in photos)  # every photo exactly once


def test_a_finished_job_leaves_the_queue(repository, queue, engine):
    save_order_with_photos(repository, PhotoStatus.PENDING)
    job = queue.claim_next()
    # the reader marks the photo as read in the order, then finishes the job
    order = repository.get(ORDER_NO)
    order.device(job.device_id).finish_reading(job.photo_id)
    repository.save(order)
    queue.finish(job)

    assert queue.claim_next() is None
    with engine.connect() as conn:
        assert conn.execute(select(reading_jobs)).all() == []


def test_a_released_job_is_tried_again_with_the_error_kept(repository, queue, engine):
    save_order_with_photos(repository, PhotoStatus.PENDING)
    first = queue.claim_next()
    queue.release(first, "timeout " * 100)

    again = queue.claim_next()
    assert (again.photo_id, again.attempt) == (first.photo_id, 2)
    with engine.connect() as conn:
        assert len(conn.execute(select(reading_jobs.c.last_error)).scalar_one()) == 200


def test_a_job_whose_worker_stopped_answering_is_taken_again_after_the_lease(repository, engine):
    save_order_with_photos(repository, PhotoStatus.PENDING)
    queue = SqlReadingQueue(engine, lease=timedelta(minutes=10))
    job = queue.claim_next()
    assert queue.claim_next() is None  # still within the lease

    with engine.begin() as conn:  # pretend the worker took it 11 minutes ago and then died
        conn.execute(update(reading_jobs).values(started_at=text("now() - interval '11 minutes'")))

    again = queue.claim_next()
    assert (again.photo_id, again.attempt) == (job.photo_id, 2)


def test_a_photo_tried_again_by_a_person_is_queued_again(repository, queue):
    save_order_with_photos(repository, PhotoStatus.PENDING)
    job = queue.claim_next()
    order = repository.get(ORDER_NO)
    order.device(job.device_id).fail_reading(job.photo_id, "crashed")
    repository.save(order)
    queue.finish(job)
    assert queue.claim_next() is None

    order = repository.get(ORDER_NO)
    order.device(job.device_id).retry_reading(job.photo_id)
    repository.save(order)

    again = queue.claim_next()
    assert (again.photo_id, again.attempt) == (job.photo_id, 1)  # a new job, counted from the start


def test_saving_the_order_while_a_photo_is_being_read_keeps_the_job(repository, queue):
    save_order_with_photos(repository, PhotoStatus.PENDING)
    job = queue.claim_next()

    order = repository.get(ORDER_NO)  # someone changes the order meanwhile; its photo rows are rewritten
    order.customer = "Changed"
    repository.save(order)

    assert queue.claim_next() is None  # the photo is still taken by the first worker, not queued twice
    queue.finish(job)
