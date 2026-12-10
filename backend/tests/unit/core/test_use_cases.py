"""Use cases with in-memory fakes. All values are made up."""

from uuid import UUID

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.errors import (
    ConcurrentModification,
    DeviceAlreadyApproved,
    DeviceNotReviewed,
    InvalidPhoto,
    OrderAlreadyExists,
    OrderNotFound,
)
from app.core.domain.fields import FieldStatus, Source
from app.core.ports.ocr_reader import DetectedField
from app.core.use_cases.manage_orders import AddDevice, AddPanel, CreateOrder, MarkPanelEmpty
from app.core.use_cases.read_device_photos import ReadDevicePhotos
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice
from tests.unit.core.fakes import (
    FakeOcrReader,
    FakeVisionReader,
    InMemoryOrderRepository,
    InMemoryPhotoStorage,
)

ORDER_NO = "1234567890"
FRONT = b"front-photo"
SIDE = b"side-photo"
ID_CROP = b"id-crop"

VALUES = {
    "mlfb": "3WA1234-5AB67-8CD9",
    "mlfb_options": "A12 B34",
    "id_no": "OE/123456789012",
    "in_rating": "1000A",
    "yellow_label": "-QA1 / -ABC01",
}


def detected(name, confidence=0.99, value=None, crop=None, corrected=False, box=None) -> DetectedField:
    return DetectedField(name, value or VALUES[name], confidence, corrected, crop, box)


# front photo: ID, In and yellow label; side photo: MLFB and options
STRONG_OCR = {
    FRONT: [detected("id_no"), detected("in_rating"), detected("yellow_label")],
    SIDE: [detected("mlfb"), detected("mlfb_options")],
}


@pytest.fixture
def orders():
    return InMemoryOrderRepository()


@pytest.fixture
def storage():
    return InMemoryPhotoStorage()


def setup_device(orders) -> UUID:
    CreateOrder(orders).execute(ORDER_NO, customer="Test customer", cubicle_type="Test type", user="tester")
    AddPanel(orders).execute(ORDER_NO, 1, user="tester")
    return AddDevice(orders).execute(ORDER_NO, 1, DeviceType.CIRCUIT_BREAKER, user="tester")


def read(orders, storage, ocr_detections, vision=None, images=(FRONT, SIDE)):
    device_id = setup_device(orders)
    use_case = ReadDevicePhotos(orders, storage, FakeOcrReader(ocr_detections), vision)
    use_case.execute(ORDER_NO, device_id, list(images), user="tester")
    return device_id, orders.get(ORDER_NO).device(device_id)


# --- setting up orders ----------------------------------------------------


def test_order_number_must_be_unique(orders):
    CreateOrder(orders).execute(ORDER_NO, user="tester")
    with pytest.raises(OrderAlreadyExists):
        CreateOrder(orders).execute(ORDER_NO, user="tester")


def test_unknown_order_raises(orders):
    with pytest.raises(OrderNotFound):
        AddPanel(orders).execute(ORDER_NO, 1, user="tester")


def test_panel_can_be_marked_empty(orders):
    CreateOrder(orders).execute(ORDER_NO, user="tester")
    AddPanel(orders).execute(ORDER_NO, 3, user="tester")
    MarkPanelEmpty(orders).execute(ORDER_NO, 3, user="tester")
    assert orders.get(ORDER_NO).panel(3).no_devices


# --- reading photos -------------------------------------------------------


def test_photos_are_stored_and_merged_into_one_device(orders, storage):
    _, device = read(orders, storage, STRONG_OCR)
    assert len(device.photos) == 2
    assert set(storage.files.values()) == {FRONT, SIDE}
    assert {name: f.value for name, f in device.fields.items()} == VALUES


def test_ocr_reads_the_stored_copy_not_the_upload(orders):
    # the real storage turns photos upright and strips metadata; OCR must see that version
    storage = InMemoryPhotoStorage(clean=lambda data: b"clean-" + data)
    clean_ocr = {b"clean-" + image: detections for image, detections in STRONG_OCR.items()}

    _, device = read(orders, storage, clean_ocr)

    assert {name: f.value for name, f in device.fields.items()} == VALUES


def test_an_invalid_photo_rejects_the_whole_upload(orders):
    def clean(data: bytes) -> bytes:
        if data == b"not-an-image":
            raise InvalidPhoto("not an image")
        return data

    device_id = setup_device(orders)
    use_case = ReadDevicePhotos(orders, InMemoryPhotoStorage(clean), FakeOcrReader(STRONG_OCR))
    with pytest.raises(InvalidPhoto):
        use_case.execute(ORDER_NO, device_id, [FRONT, b"not-an-image"], user="tester")

    assert orders.get(ORDER_NO).device(device_id).photos == []  # nothing from this upload was saved


def test_strong_readings_are_ready_and_the_llm_is_not_asked(orders, storage):
    vision = FakeVisionReader()
    _, device = read(orders, storage, STRONG_OCR, vision)
    assert device.fields_needing_review == []
    assert vision.calls == []


def test_reading_does_not_approve_the_device(orders, storage):
    _, device = read(orders, storage, STRONG_OCR)
    assert not device.is_approved


def test_weak_field_is_sent_to_the_llm_as_a_crop_and_becomes_ready_when_it_agrees(orders, storage):
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", 0.70, crop=ID_CROP), detected("in_rating"), detected("yellow_label")]}
    vision = FakeVisionReader({(ID_CROP, "id_no"): VALUES["id_no"]})

    _, device = read(orders, storage, ocr, vision)

    assert vision.calls == [(ID_CROP, "id_no")]
    assert device.fields["id_no"].status is FieldStatus.READY


def test_llm_disagreeing_keeps_the_field_in_review(orders, storage):
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", 0.70, crop=ID_CROP), detected("in_rating"), detected("yellow_label")]}
    vision = FakeVisionReader({(ID_CROP, "id_no"): "OE/210987654321"})

    _, device = read(orders, storage, ocr, vision)

    assert device.fields_needing_review == ["id_no"]
    assert device.fields["id_no"].has_conflict


def test_field_missed_by_ocr_is_asked_on_each_photo_until_the_llm_reads_it(orders, storage):
    ocr = {FRONT: [detected("id_no"), detected("yellow_label")], SIDE: [detected("mlfb"), detected("mlfb_options")]}
    vision = FakeVisionReader({(SIDE, "in_rating"): VALUES["in_rating"]})

    _, device = read(orders, storage, ocr, vision)

    assert vision.calls == [(FRONT, "in_rating"), (SIDE, "in_rating")]
    in_rating = device.fields["in_rating"]
    assert in_rating.value == VALUES["in_rating"]
    assert in_rating.status is FieldStatus.NEEDS_REVIEW  # an LLM reading alone is never enough
    assert in_rating.has_reading_from(Source.LLM)


def test_without_an_llm_weak_fields_simply_stay_in_review(orders, storage):
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", 0.70), detected("in_rating"), detected("yellow_label")]}
    _, device = read(orders, storage, ocr, vision=None)
    assert device.fields_needing_review == ["id_no"]


def test_unknown_field_from_the_ocr_adapter_is_ignored(orders, storage):
    ocr = {**STRONG_OCR, SIDE: [detected("mlfb"), detected("mlfb_options"), DetectedField("serial_no", "X", 0.99, False, None)]}
    _, device = read(orders, storage, ocr)
    assert "serial_no" not in device.fields


def test_photos_of_an_approved_device_are_refused_before_anything_is_stored(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    ApproveDevice(orders).execute(ORDER_NO, device_id, "tester")
    stored_before = len(storage.files)

    use_case = ReadDevicePhotos(orders, storage, FakeOcrReader(STRONG_OCR))
    with pytest.raises(DeviceAlreadyApproved):
        use_case.execute(ORDER_NO, device_id, [FRONT], user="tester")
    assert len(storage.files) == stored_before


# --- review ---------------------------------------------------------------


def test_full_flow_weak_field_blocks_approval_until_confirmed(orders, storage):
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", 0.70), detected("in_rating"), detected("yellow_label")]}
    device_id, _ = read(orders, storage, ocr)

    with pytest.raises(DeviceNotReviewed):
        ApproveDevice(orders).execute(ORDER_NO, device_id, "tester")

    ConfirmField(orders).execute(ORDER_NO, device_id, "id_no", VALUES["id_no"], "tester")
    ApproveDevice(orders).execute(ORDER_NO, device_id, "tester")

    order = orders.get(ORDER_NO)
    assert order.device(device_id).approved_by == "tester"
    assert order.is_ready_for_report


def test_reopened_device_leaves_the_report_until_approved_again(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    ApproveDevice(orders).execute(ORDER_NO, device_id, "tester")
    ReopenDevice(orders).execute(ORDER_NO, device_id, user="tester")
    assert not orders.get(ORDER_NO).is_ready_for_report


# --- decisions made on an old screen --------------------------------------


def test_change_based_on_the_current_version_is_accepted(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    seen = orders.get(ORDER_NO).version

    ConfirmField(orders).execute(ORDER_NO, device_id, "in_rating", "1000A", "tester", expected_version=seen)

    assert orders.get(ORDER_NO).device(device_id).fields["in_rating"].confirmed_by == "tester"


def test_change_based_on_an_old_screen_is_refused_and_nothing_is_written(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    seen_by_alice = orders.get(ORDER_NO).version

    ConfirmField(orders).execute(ORDER_NO, device_id, "in_rating", "1250A", "bob")  # Bob saves in between

    with pytest.raises(ConcurrentModification):
        ConfirmField(orders).execute(ORDER_NO, device_id, "in_rating", "1000A", "alice", expected_version=seen_by_alice)
    assert orders.get(ORDER_NO).device(device_id).fields["in_rating"].value == "1250A"


def test_photos_sent_from_an_old_screen_are_refused_before_anything_is_stored(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    stale = orders.get(ORDER_NO).version - 1
    stored_before = len(storage.files)

    with pytest.raises(ConcurrentModification):
        ReadDevicePhotos(orders, storage, FakeOcrReader(STRONG_OCR)).execute(
            ORDER_NO, device_id, [FRONT], user="tester", expected_version=stale
        )
    assert len(storage.files) == stored_before


# --- who changed the order last --------------------------------------------


def test_every_change_records_who_made_it(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    assert orders.get(ORDER_NO).last_changed_by == "tester"

    ApproveDevice(orders).execute(ORDER_NO, device_id, "ali")

    order = orders.get(ORDER_NO)
    assert order.last_changed_by == "ali"
    assert order.last_changed_at is not None


def test_refusal_says_who_changed_the_order_in_between(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    seen_by_ayse = orders.get(ORDER_NO).version
    ConfirmField(orders).execute(ORDER_NO, device_id, "in_rating", "1250A", "ali")

    with pytest.raises(ConcurrentModification) as error:
        ConfirmField(orders).execute(ORDER_NO, device_id, "in_rating", "1000A", "ayse", expected_version=seen_by_ayse)

    assert error.value.changed_by == "ali"
    assert "changed by ali at" in str(error.value)


# --- where on the photo a value was read -----------------------------------

ID_BOX = (10, 20, 300, 60)


def test_ocr_reading_keeps_the_region_it_was_read_from(orders, storage):
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", box=ID_BOX), detected("in_rating"), detected("yellow_label")]}
    _, device = read(orders, storage, ocr)
    assert device.fields["id_no"].readings[0].box == ID_BOX


def test_llm_reading_on_a_crop_points_to_the_same_region(orders, storage):
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", 0.70, crop=ID_CROP, box=ID_BOX), detected("in_rating"), detected("yellow_label")]}
    vision = FakeVisionReader({(ID_CROP, "id_no"): VALUES["id_no"]})

    _, device = read(orders, storage, ocr, vision)

    llm_reading = next(r for r in device.fields["id_no"].readings if r.source is Source.LLM)
    assert llm_reading.box == ID_BOX


def test_llm_reading_on_the_whole_photo_has_no_region(orders, storage):
    ocr = {FRONT: [detected("id_no"), detected("yellow_label")], SIDE: [detected("mlfb"), detected("mlfb_options")]}
    vision = FakeVisionReader({(FRONT, "in_rating"): VALUES["in_rating"]})

    _, device = read(orders, storage, ocr, vision)

    assert device.fields["in_rating"].readings[0].box is None
