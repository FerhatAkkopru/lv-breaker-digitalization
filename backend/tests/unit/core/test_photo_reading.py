"""Uploading photos (fast) and the reading worker's use cases, with in-memory fakes. Values are made up."""

from uuid import UUID

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import PhotoStatus
from app.core.domain.errors import (
    ConcurrentModification,
    DeviceAlreadyApproved,
    DeviceBusy,
    InvalidPhoto,
    OrderHasApprovedDevices,
    OrderNotFound,
    PhotoBeingRead,
    PhotoNotFailed,
    PhotoNotPending,
    PhotosStillBeingRead,
)
from app.core.domain.fields import FieldStatus, Source
from app.core.domain.history import Action
from app.core.ports.ocr_reader import DetectedField
from app.core.use_cases.device_photos import AddDevicePhotos, RemovePhoto, RetryPhotoReading
from app.core.use_cases.manage_orders import (
    AddDevice,
    AddPanel,
    CreateOrder,
    DeleteOrder,
    EditOrder,
    RemoveDevice,
    RemovePanel,
)
from app.core.use_cases.read_photo import READER, FailPhotoReading, ReadPhoto
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice
from tests.unit.core.fakes import FakeOcrReader, FakeVisionReader, InMemoryOrderRepository, InMemoryPhotoStorage

ORDER_NO = "1234567890"
FRONT = b"front-photo"
SIDE = b"side-photo"
ID_BOX = (10, 20, 300, 60)

VALUES = {
    "mlfb": "3WA1234-5AB67-8CD9",
    "mlfb_options": "A12 B34",
    "id_no": "OE/123456789012",
    "in_rating": "1000A",
    "yellow_label": "-QA1 / -ABC01",
}


def detected(name, confidence=0.99, box=None, value=None) -> DetectedField:
    return DetectedField(name, value or VALUES[name], confidence, False, box)


STRONG_OCR = {
    FRONT: [detected("id_no"), detected("in_rating"), detected("yellow_label")],
    SIDE: [detected("mlfb"), detected("mlfb_options")],
}


class CountingOcr(FakeOcrReader):
    def __init__(self, detections):
        super().__init__(detections)
        self.calls = 0

    def read(self, image, device_type):
        self.calls += 1
        return super().read(image, device_type)


@pytest.fixture
def orders():
    return InMemoryOrderRepository()


@pytest.fixture
def storage():
    return InMemoryPhotoStorage()


def setup_device(orders) -> UUID:
    CreateOrder(orders).execute(ORDER_NO, user="tester")
    AddPanel(orders).execute(ORDER_NO, 1, user="tester")
    return AddDevice(orders).execute(ORDER_NO, 1, DeviceType.CIRCUIT_BREAKER, user="tester")


def upload(orders, storage, images=(FRONT, SIDE)) -> tuple[UUID, list[UUID]]:
    device_id = setup_device(orders)
    photo_ids = AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, list(images), user="tester")
    return device_id, photo_ids


def device_of(orders, device_id):
    return orders.get(ORDER_NO).device(device_id)


# --- uploading --------------------------------------------------------------


def test_upload_stores_the_photos_and_queues_them_without_reading(orders, storage):
    device_id, photo_ids = upload(orders, storage)

    device = device_of(orders, device_id)
    assert [photo.id for photo in device.photos] == photo_ids
    assert [photo.status for photo in device.photos] == [PhotoStatus.PENDING, PhotoStatus.PENDING]
    assert all(field.readings == [] for field in device.fields.values())
    assert set(storage.files.values()) == {FRONT, SIDE}


def test_each_photo_is_stored_turned_as_the_person_turned_it(orders, storage):
    device_id = setup_device(orders)

    AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, [FRONT, SIDE], user="tester", turns=[1, 0])

    assert sorted(storage.files.values()) == sorted([FRONT + b"~1", SIDE])


def test_an_invalid_photo_rejects_the_whole_upload_and_leaves_no_files(orders):
    def clean(data: bytes) -> bytes:
        if data == b"not-an-image":
            raise InvalidPhoto("not an image")
        return data

    storage = InMemoryPhotoStorage(clean)
    device_id = setup_device(orders)
    with pytest.raises(InvalidPhoto):
        AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, [FRONT, b"not-an-image"], user="tester")

    assert device_of(orders, device_id).photos == []
    assert storage.files == {}  # the front photo written before the refusal was deleted again


def test_upload_from_an_old_screen_is_refused_before_anything_is_stored(orders, storage):
    device_id = setup_device(orders)
    stale = orders.get(ORDER_NO).version - 1
    with pytest.raises(ConcurrentModification):
        AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, [FRONT], user="tester", expected_version=stale)
    assert storage.files == {}


def test_photos_of_an_approved_device_are_refused(orders, storage):
    device_id, photo_ids = upload(orders, storage, [FRONT, SIDE])
    reader = ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR))
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)
    ApproveDevice(orders).execute(ORDER_NO, device_id, "tester")

    with pytest.raises(DeviceAlreadyApproved):
        AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, [FRONT], user="tester")


# --- reading ----------------------------------------------------------------


def test_reading_a_photo_adds_its_readings_and_records_the_reader(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)

    assert ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR)).execute(ORDER_NO, device_id, front_id) is True

    order = orders.get(ORDER_NO)
    device = order.device(device_id)
    assert device.photo(front_id).status is PhotoStatus.READ
    assert device.fields["id_no"].value == VALUES["id_no"]
    assert device.fields["id_no"].readings[0].photo_id == front_id
    assert order.last_changed_by == READER


def test_a_photo_is_read_only_once(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    ocr = CountingOcr(STRONG_OCR)
    reader = ReadPhoto(orders, storage, ocr)

    reader.execute(ORDER_NO, device_id, front_id)
    assert reader.execute(ORDER_NO, device_id, front_id) is False
    assert ocr.calls == 1
    assert len(device_of(orders, device_id).fields["id_no"].readings) == 1


def test_ocr_reads_the_stored_copy_not_the_upload(orders):
    storage = InMemoryPhotoStorage(clean=lambda data: b"clean-" + data)
    clean_ocr = {b"clean-" + image: detections for image, detections in STRONG_OCR.items()}
    device_id, photo_ids = upload(orders, storage)

    reader = ReadPhoto(orders, storage, FakeOcrReader(clean_ocr))
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)

    assert {name: f.value for name, f in device_of(orders, device_id).fields.items()} == VALUES


def test_device_cannot_be_approved_while_photos_are_being_read(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR)).execute(ORDER_NO, device_id, front_id)

    with pytest.raises(PhotosStillBeingRead):
        ApproveDevice(orders).execute(ORDER_NO, device_id, "tester")


def test_a_person_saving_while_ocr_runs_keeps_their_change(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)

    class PersonSavesDuringOcr(CountingOcr):
        def read(self, image, device_type):
            # Ali confirms a field while OCR is busy with this photo
            ConfirmField(orders).execute(ORDER_NO, device_id, "mlfb", VALUES["mlfb"], "ali")
            return super().read(image, device_type)

    ocr = PersonSavesDuringOcr(STRONG_OCR)
    ReadPhoto(orders, storage, ocr).execute(ORDER_NO, device_id, front_id)

    device = device_of(orders, device_id)
    assert device.fields["mlfb"].confirmed_by == "ali"  # not overwritten by the reader
    assert device.fields["id_no"].value == VALUES["id_no"]  # the reader's readings are there too
    assert ocr.calls == 1


def test_the_reader_retries_when_someone_saves_just_before_it(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)

    class SomeoneSavesFirst(InMemoryOrderRepository):
        """Before the reader's first save, Ali's save lands; the reader's save then meets a newer version."""

        def __init__(self, inner):
            self.__dict__.update(inner.__dict__)
            self.interrupted = False

        def save(self, order):
            if order.last_changed_by == READER and not self.interrupted:
                self.interrupted = True
                ConfirmField(self).execute(ORDER_NO, device_id, "mlfb", VALUES["mlfb"], "ali")
            super().save(order)

    racing = SomeoneSavesFirst(orders)
    assert ReadPhoto(racing, storage, FakeOcrReader(STRONG_OCR)).execute(ORDER_NO, device_id, front_id) is True

    device = racing.get(ORDER_NO).device(device_id)
    assert device.fields["mlfb"].confirmed_by == "ali"
    assert device.photo(front_id).status is PhotoStatus.READ


# --- second opinion ---------------------------------------------------------


def test_the_llm_is_asked_only_after_the_last_photo_and_on_the_region_ocr_used(orders, storage):
    ocr = {FRONT: [detected("id_no", 0.70, box=ID_BOX), detected("in_rating"), detected("yellow_label")], SIDE: STRONG_OCR[SIDE]}
    device_id, (front_id, side_id) = upload(orders, storage)
    front_name = device_of(orders, device_id).photo(front_id).stored_name
    id_crop = f"{front_name}@{ID_BOX}".encode()
    vision = FakeVisionReader({(id_crop, "id_no"): VALUES["id_no"]})
    reader = ReadPhoto(orders, storage, FakeOcrReader(ocr), vision)

    reader.execute(ORDER_NO, device_id, front_id)
    assert vision.calls == []  # the side photo is still waiting; it might read the field itself

    reader.execute(ORDER_NO, device_id, side_id)
    assert vision.calls == [(id_crop, "id_no")]
    assert device_of(orders, device_id).fields["id_no"].status is FieldStatus.READY


def test_a_field_ocr_did_not_find_goes_to_a_person_and_no_whole_photo_is_sent(orders, storage):
    ocr = {FRONT: [detected("id_no"), detected("yellow_label")], SIDE: STRONG_OCR[SIDE]}
    vision = FakeVisionReader({(SIDE, "in_rating"): VALUES["in_rating"]})
    device_id, photo_ids = upload(orders, storage)
    reader = ReadPhoto(orders, storage, FakeOcrReader(ocr), vision)
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)

    assert vision.calls == []  # no region to cut out: nothing is sent
    in_rating = device_of(orders, device_id).fields["in_rating"]
    assert in_rating.status is FieldStatus.NEEDS_REVIEW
    assert not in_rating.has_reading_from(Source.LLM)


def weak_id_ocr():
    return {FRONT: [detected("id_no", 0.70, box=ID_BOX), detected("in_rating"), detected("yellow_label")], SIDE: STRONG_OCR[SIDE]}


def test_an_llm_reading_alone_never_makes_a_field_reliable(orders, storage):
    device_id, (front_id, side_id) = upload(orders, storage)
    front_name = device_of(orders, device_id).photo(front_id).stored_name
    other_value = "OE/999999999999"
    vision = FakeVisionReader({(f"{front_name}@{ID_BOX}".encode(), "id_no"): other_value})
    reader = ReadPhoto(orders, storage, FakeOcrReader(weak_id_ocr()), vision)
    for photo_id in (front_id, side_id):
        reader.execute(ORDER_NO, device_id, photo_id)

    id_no = device_of(orders, device_id).fields["id_no"]
    assert id_no.status is FieldStatus.NEEDS_REVIEW  # OCR and LLM disagree: a person decides
    assert id_no.has_conflict


def test_a_save_in_between_applies_the_answers_again_without_asking_the_llm_twice(orders, storage):
    device_id, (front_id, side_id) = upload(orders, storage)
    front_name = device_of(orders, device_id).photo(front_id).stored_name
    vision = FakeVisionReader({(f"{front_name}@{ID_BOX}".encode(), "id_no"): VALUES["id_no"]})
    ReadPhoto(orders, storage, FakeOcrReader(weak_id_ocr())).execute(ORDER_NO, device_id, front_id)

    class AliSavesWhileTheLlmAnswers(InMemoryOrderRepository):
        def __init__(self, inner):
            self.__dict__.update(inner.__dict__)
            self.interrupted = False

        def save(self, order):
            llm_answer_saved = any(
                f.has_reading_from(Source.LLM) for f in order.device(device_id).fields.values()
            )
            if llm_answer_saved and not self.interrupted:
                self.interrupted = True
                ConfirmField(self).execute(ORDER_NO, device_id, "mlfb", VALUES["mlfb"], "ali")
            super().save(order)

    racing = AliSavesWhileTheLlmAnswers(orders)
    ReadPhoto(racing, storage, FakeOcrReader(weak_id_ocr()), vision).execute(ORDER_NO, device_id, side_id)

    device = racing.get(ORDER_NO).device(device_id)
    assert len(vision.calls) == 1
    assert device.fields["mlfb"].confirmed_by == "ali"
    assert device.fields["id_no"].status is FieldStatus.READY  # OCR and LLM agree


def test_a_field_a_person_decided_while_the_llm_was_thinking_keeps_the_decision(orders, storage):
    device_id, (front_id, side_id) = upload(orders, storage)
    ReadPhoto(orders, storage, FakeOcrReader(weak_id_ocr())).execute(ORDER_NO, device_id, front_id)

    class AliDecidesFirst(FakeVisionReader):
        def read_field(self, image, field):
            ConfirmField(orders).execute(ORDER_NO, device_id, "id_no", "OE/111111111111", "ali")
            return VALUES["id_no"]

    ReadPhoto(orders, storage, FakeOcrReader(weak_id_ocr()), AliDecidesFirst()).execute(ORDER_NO, device_id, side_id)

    id_no = device_of(orders, device_id).fields["id_no"]
    assert (id_no.value, id_no.confirmed_by) == ("OE/111111111111", "ali")
    assert not id_no.has_reading_from(Source.LLM)


def test_no_answer_from_the_llm_leaves_the_ocr_readings_saved(orders, storage):
    device_id, photo_ids = upload(orders, storage)
    vision = FakeVisionReader()  # answers None, like an adapter that could not reach the model
    reader = ReadPhoto(orders, storage, FakeOcrReader(weak_id_ocr()), vision)
    for photo_id in photo_ids:
        assert reader.execute(ORDER_NO, device_id, photo_id) is True

    device = device_of(orders, device_id)
    assert len(vision.calls) == 1
    assert not device.photos_being_read
    assert device.fields["id_no"].status is FieldStatus.NEEDS_REVIEW


# --- failing and trying again ----------------------------------------------


def test_a_failed_photo_shows_why_and_can_be_tried_again(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)

    FailPhotoReading(orders).execute(ORDER_NO, device_id, front_id, "NotImplementedError:\n  crashed " + "x" * 500)

    photo = device_of(orders, device_id).photo(front_id)
    assert photo.status is PhotoStatus.FAILED
    assert photo.error.startswith("NotImplementedError: crashed")
    assert len(photo.error) == 200
    assert orders.get(ORDER_NO).last_changed_by == READER

    RetryPhotoReading(orders).execute(ORDER_NO, device_id, front_id, user="ali")
    photo = device_of(orders, device_id).photo(front_id)
    assert (photo.status, photo.error) == (PhotoStatus.PENDING, None)
    assert orders.get(ORDER_NO).last_changed_by == "ali"


def test_only_a_failed_photo_can_be_tried_again(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    with pytest.raises(PhotoNotFailed):
        RetryPhotoReading(orders).execute(ORDER_NO, device_id, front_id, user="ali")


def test_a_failed_photo_is_not_read_until_it_is_tried_again(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    FailPhotoReading(orders).execute(ORDER_NO, device_id, front_id, "crashed")
    ocr = CountingOcr(STRONG_OCR)

    assert ReadPhoto(orders, storage, ocr).execute(ORDER_NO, device_id, front_id) is False
    assert ocr.calls == 0


def test_the_domain_refuses_to_finish_a_photo_that_is_not_waiting(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    device = device_of(orders, device_id)
    device.finish_reading(front_id)
    with pytest.raises(PhotoNotPending):
        device.finish_reading(front_id)


# --- removing a photo -------------------------------------------------------


def test_removing_a_photo_deletes_it_with_its_file_and_its_readings(orders, storage):
    device_id, (front_id, side_id) = upload(orders, storage)
    reader = ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR))
    reader.execute(ORDER_NO, device_id, front_id)
    reader.execute(ORDER_NO, device_id, side_id)
    front_file = device_of(orders, device_id).photo(front_id).stored_name

    RemovePhoto(orders, storage).execute(ORDER_NO, device_id, front_id, user="ali")

    device = device_of(orders, device_id)
    assert [photo.id for photo in device.photos] == [side_id]
    assert front_file not in storage.files
    assert device.fields["id_no"].readings == []  # read only from the front photo
    assert device.fields["id_no"].status is FieldStatus.NEEDS_REVIEW
    assert device.fields["mlfb"].status is FieldStatus.READY  # read from the side photo, untouched
    assert orders.get(ORDER_NO).last_changed_by == "ali"


def test_a_photo_still_waiting_to_be_read_cannot_be_removed(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    with pytest.raises(PhotoBeingRead):
        RemovePhoto(orders, storage).execute(ORDER_NO, device_id, front_id, user="ali")
    assert len(device_of(orders, device_id).photos) == 2
    assert len(storage.files) == 2


def test_a_photo_of_an_approved_device_cannot_be_removed(orders, storage):
    device_id, (front_id, side_id) = upload(orders, storage)
    reader = ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR))
    reader.execute(ORDER_NO, device_id, front_id)
    reader.execute(ORDER_NO, device_id, side_id)
    ApproveDevice(orders).execute(ORDER_NO, device_id, "ali")

    with pytest.raises(DeviceAlreadyApproved):
        RemovePhoto(orders, storage).execute(ORDER_NO, device_id, front_id, user="ali")


def test_a_failed_photo_can_be_removed(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    FailPhotoReading(orders).execute(ORDER_NO, device_id, front_id, "crashed")

    RemovePhoto(orders, storage).execute(ORDER_NO, device_id, front_id, user="ali")

    assert front_id not in [photo.id for photo in device_of(orders, device_id).photos]
    assert len(storage.files) == 1


def test_removing_a_photo_from_an_outdated_screen_is_refused(orders, storage):
    device_id, (front_id, _) = upload(orders, storage)
    FailPhotoReading(orders).execute(ORDER_NO, device_id, front_id, "crashed")
    stale = orders.get(ORDER_NO).version - 1

    with pytest.raises(ConcurrentModification):
        RemovePhoto(orders, storage).execute(ORDER_NO, device_id, front_id, user="ali", expected_version=stale)
    assert len(storage.files) == 2


# --- removing a device or a panel with its photos ----------------------------


def read_all(orders, storage, device_id, photo_ids):
    reader = ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR))
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)


def test_removing_a_device_deletes_its_photo_files(orders, storage):
    device_id, photo_ids = upload(orders, storage)
    read_all(orders, storage, device_id, photo_ids)

    RemoveDevice(orders, storage).execute(ORDER_NO, device_id, user="ali")

    assert orders.get(ORDER_NO).panel(1).devices == []
    assert storage.files == {}
    assert orders.get(ORDER_NO).last_changed_by == "ali"


def test_removing_a_panel_deletes_the_photo_files_of_all_its_devices(orders, storage):
    first, first_photos = upload(orders, storage)
    read_all(orders, storage, first, first_photos)
    second = AddDevice(orders).execute(ORDER_NO, 1, DeviceType.CIRCUIT_BREAKER, user="tester")
    second_photos = AddDevicePhotos(orders, storage).execute(ORDER_NO, second, [FRONT], user="tester")
    read_all(orders, storage, second, second_photos)
    assert len(storage.files) == 3

    RemovePanel(orders, storage).execute(ORDER_NO, 1, user="ali")

    assert orders.get(ORDER_NO).panels == {}
    assert storage.files == {}



# --- correcting and deleting an order ---------------------------------------


def test_correcting_the_customer_is_saved_and_recorded(orders):
    CreateOrder(orders).execute(ORDER_NO, "Old customer", "S8", user="tester")

    EditOrder(orders).execute(ORDER_NO, "  New customer ", "S8", user="ali")

    order = orders.get(ORDER_NO)
    assert (order.customer, order.cubicle_type, order.last_changed_by) == ("New customer", "S8", "ali")
    latest = orders.history(ORDER_NO, None, 1)[0]
    assert (latest.user, latest.action, latest.detail) == ("ali", Action.ORDER_EDITED, "customer: New customer")


def test_saving_the_details_unchanged_changes_nothing(orders):
    CreateOrder(orders).execute(ORDER_NO, "Customer", "S8", user="tester")
    saves = orders.save_count

    EditOrder(orders).execute(ORDER_NO, "Customer", "S8", user="ali")

    assert orders.save_count == saves
    assert orders.get(ORDER_NO).version == 1


def test_editing_an_order_someone_changed_since_is_refused(orders):
    CreateOrder(orders).execute(ORDER_NO, user="tester")
    AddPanel(orders).execute(ORDER_NO, 1, user="ayse")  # version 1 -> 2 while Ali looks at version 1

    with pytest.raises(ConcurrentModification):
        EditOrder(orders).execute(ORDER_NO, "Customer", "", user="ali", expected_version=1)


def test_deleting_an_order_removes_it_with_its_photo_files_and_history(orders, storage):
    device_id, photo_ids = upload(orders, storage)
    read_all(orders, storage, device_id, photo_ids)

    DeleteOrder(orders, storage).execute(ORDER_NO, user="ali")

    assert orders.get(ORDER_NO) is None
    assert storage.files == {}
    assert orders.history(ORDER_NO, None, 10) == []
    with pytest.raises(OrderNotFound):
        DeleteOrder(orders, storage).execute(ORDER_NO, user="ali")


def test_an_order_with_approved_work_is_deleted_only_after_reopening_it(orders, storage):
    device_id, photo_ids = upload(orders, storage)
    read_all(orders, storage, device_id, photo_ids)
    ApproveDevice(orders).execute(ORDER_NO, device_id, user="ali")

    with pytest.raises(OrderHasApprovedDevices):
        DeleteOrder(orders, storage).execute(ORDER_NO, user="ali")
    assert len(storage.files) == 2

    ReopenDevice(orders).execute(ORDER_NO, device_id, user="ali")
    DeleteOrder(orders, storage).execute(ORDER_NO, user="ali")
    assert orders.get(ORDER_NO) is None


def test_an_order_whose_photos_are_still_being_read_cannot_be_deleted(orders, storage):
    upload(orders, storage)  # not read yet: the worker could still write to it

    with pytest.raises(DeviceBusy):
        DeleteOrder(orders, storage).execute(ORDER_NO, user="ali")
    assert orders.get(ORDER_NO) is not None


def test_deleting_an_order_someone_changed_since_is_refused(orders, storage):
    CreateOrder(orders).execute(ORDER_NO, user="tester")
    AddPanel(orders).execute(ORDER_NO, 1, user="ayse")

    with pytest.raises(ConcurrentModification):
        DeleteOrder(orders, storage).execute(ORDER_NO, user="ali", expected_version=1)
    assert orders.get(ORDER_NO) is not None


def test_the_reader_signs_its_history_lines_with_what_it_did():
    orders, storage = InMemoryOrderRepository(), InMemoryPhotoStorage()
    device_id, (front_id, side_id) = upload(orders, storage)
    ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR)).execute(ORDER_NO, device_id, front_id)
    FailPhotoReading(orders).execute(ORDER_NO, device_id, side_id, "OCR crashed")

    entries = orders.history(ORDER_NO, device_id, 10)
    assert [(e.user, e.action, e.detail) for e in entries] == [
        (READER, Action.PHOTO_FAILED, "photo 2: OCR crashed"),
        (READER, Action.PHOTO_READ, "photo 1: 3 value(s) found"),
        ("tester", Action.PHOTOS_UPLOADED, "2 photo(s)"),
        ("tester", Action.DEVICE_ADDED, None),
    ]
