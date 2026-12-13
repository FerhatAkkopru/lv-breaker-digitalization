"""Setting up orders and reviewing devices, with in-memory fakes. All values are made up.

Uploading and reading photos have their own tests in test_photo_reading.py.
"""

from uuid import UUID

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.errors import (
    ConcurrentModification,
    DeviceNotReviewed,
    OrderAlreadyExists,
    OrderNotFound,
)
from app.core.domain.fields import FieldStatus, Source
from app.core.domain.history import Action
from app.core.ports.ocr_reader import DetectedField
from app.core.use_cases.manage_orders import AddDevice, AddPanel, CreateOrder, MarkPanelEmpty, RemoveDevice
from app.core.use_cases.device_photos import AddDevicePhotos, RemovePhoto
from app.core.use_cases.read_photo import ReadPhoto
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice, UndoFieldConfirmation
from app.core.use_cases.view_orders import GetHistory, SearchDevices
from tests.unit.core.fakes import (
    FakeOcrReader,
    FakeVisionReader,
    InMemoryOrderRepository,
    InMemoryPhotoStorage,
)

ORDER_NO = "1234567890"
FRONT = b"front-photo"
SIDE = b"side-photo"

VALUES = {
    "mlfb": "3WA1234-5AB67-8CD9",
    "mlfb_options": "A12 B34",
    "id_no": "OE/123456789012",
    "in_rating": "1000A",
    "yellow_label": "-QA1 / -ABC01",
}


def detected(name, confidence=0.99, value=None, corrected=False, box=None) -> DetectedField:
    return DetectedField(name, value or VALUES[name], confidence, corrected, box)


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
    """Upload the photos and let the reader read every one of them, as the worker would."""
    device_id = setup_device(orders)
    photo_ids = AddDevicePhotos(orders, storage).execute(ORDER_NO, device_id, list(images), user="tester")
    reader = ReadPhoto(orders, storage, FakeOcrReader(ocr_detections), vision)
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)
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



# --- who changed the order last --------------------------------------------


def test_every_change_records_who_made_it(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    assert orders.get(ORDER_NO).last_changed_by == "OCR"  # the reader saved last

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
    ocr = {**STRONG_OCR, FRONT: [detected("id_no", 0.70, box=ID_BOX), detected("in_rating"), detected("yellow_label")]}
    front_region = f"photo-1.jpg@{ID_BOX}".encode()  # what the fake storage cuts out of the first photo
    vision = FakeVisionReader({(front_region, "id_no"): VALUES["id_no"]})

    _, device = read(orders, storage, ocr, vision)

    llm_reading = next(r for r in device.fields["id_no"].readings if r.source is Source.LLM)
    assert llm_reading.box == ID_BOX


# --- search ----------------------------------------------------------------


def test_search_needs_three_characters_and_looks_only_at_current_values():
    orders = InMemoryOrderRepository()
    CreateOrder(orders).execute(ORDER_NO, user="ali")
    AddPanel(orders).execute(ORDER_NO, 2, user="ali")
    device_id = AddDevice(orders).execute(ORDER_NO, 2, DeviceType.CIRCUIT_BREAKER, user="ali")
    ConfirmField(orders).execute(ORDER_NO, device_id, "mlfb", VALUES["mlfb"], user="ali")

    (match,) = SearchDevices(orders).execute(" 3wa1234 ")
    assert (match.panel_number, match.device_number, match.field) == (2, 1, "mlfb")
    assert match.values == {"mlfb": VALUES["mlfb"]}
    assert SearchDevices(orders).execute("3w") == []
    assert SearchDevices(orders).execute() == []  # nothing asked, nothing listed


def test_devices_are_found_by_panel_and_type_with_their_values():
    orders = InMemoryOrderRepository()
    CreateOrder(orders).execute(ORDER_NO, user="ali")
    for panel in (1, 2):
        AddPanel(orders).execute(ORDER_NO, panel, user="ali")
    first = AddDevice(orders).execute(ORDER_NO, 2, DeviceType.CURRENT_TRANSFORMER, user="ali")
    second = AddDevice(orders).execute(ORDER_NO, 2, DeviceType.CURRENT_TRANSFORMER, user="ali")
    AddDevice(orders).execute(ORDER_NO, 2, DeviceType.VOLTAGE_TRANSFORMER, user="ali")
    AddDevice(orders).execute(ORDER_NO, 1, DeviceType.CURRENT_TRANSFORMER, user="ali")
    ConfirmField(orders).execute(ORDER_NO, second, "ratio", "2000/1A", user="ali")

    found = SearchDevices(orders).execute(panel_number=2, device_type="current_transformer")

    assert [(m.device_id, m.device_number) for m in found] == [(first, 1), (second, 2)]
    assert [m.values for m in found] == [{}, {"ratio": "2000/1A"}]
    assert (found[0].field, found[0].value) == (None, None)  # found by the filters, no text
    assert len(SearchDevices(orders).execute(order_no=ORDER_NO)) == 4  # every device of the order


# --- history ---------------------------------------------------------------


def test_every_change_leaves_a_line_in_the_history_newest_first():
    orders, storage = InMemoryOrderRepository(), InMemoryPhotoStorage()
    CreateOrder(orders).execute(ORDER_NO, user="ali")
    AddPanel(orders).execute(ORDER_NO, 3, user="ali")
    device_id = AddDevice(orders).execute(ORDER_NO, 3, DeviceType.CIRCUIT_BREAKER, user="ayse")
    ConfirmField(orders).execute(ORDER_NO, device_id, "id_no", "OE/1234", "ayse", accept_invalid_format=True)
    RemoveDevice(orders, storage).execute(ORDER_NO, device_id, user="ali")

    entries = GetHistory(orders).execute(ORDER_NO)
    assert [(e.user, e.action, e.panel_number, e.detail) for e in entries] == [
        ("ali", Action.DEVICE_REMOVED, 3, None),
        ("ayse", Action.FIELD_CONFIRMED, 3, "ID number: OE/1234 (unexpected format kept)"),
        ("ayse", Action.DEVICE_ADDED, 3, None),
        ("ali", Action.PANEL_ADDED, 3, None),
        ("ali", Action.ORDER_CREATED, None, None),
    ]
    assert all(e.at is not None for e in entries)
    # a removed device's lines stay and can still be asked for
    assert [e.action for e in GetHistory(orders).execute(ORDER_NO, device_id)] == [
        Action.DEVICE_REMOVED, Action.FIELD_CONFIRMED, Action.DEVICE_ADDED
    ]


def test_a_decision_taken_back_is_recorded_and_the_reading_decides_again(orders, storage):
    device_id, _ = read(orders, storage, STRONG_OCR)
    ConfirmField(orders).execute(ORDER_NO, device_id, "id_no", "OE/210987654321", "ayse")  # chosen by mistake

    UndoFieldConfirmation(orders).execute(ORDER_NO, device_id, "id_no", user="ayse")

    field = orders.get(ORDER_NO).device(device_id).fields["id_no"]
    assert (field.value, field.status, field.confirmed_by) == (VALUES["id_no"], FieldStatus.READY, None)
    latest = GetHistory(orders).execute(ORDER_NO)[0]
    assert (latest.user, latest.action, latest.detail) == ("ayse", Action.FIELD_UNDONE, "ID number")


def test_removing_the_photo_a_choice_rested_on_says_which_decision_to_check_again(orders, storage):
    device_id, device = read(orders, storage, STRONG_OCR)
    front = device.photos[0].id
    ConfirmField(orders).execute(ORDER_NO, device_id, "id_no", VALUES["id_no"], "ali")
    ConfirmField(orders).execute(ORDER_NO, device_id, "mlfb", VALUES["mlfb"], "ali")  # from the side photo

    RemovePhoto(orders, storage).execute(ORDER_NO, device_id, front, user="ali")

    fields = orders.get(ORDER_NO).device(device_id).fields
    assert (fields["id_no"].status, fields["id_no"].value) == (FieldStatus.NEEDS_REVIEW, VALUES["id_no"])
    assert fields["mlfb"].status is FieldStatus.CONFIRMED
    latest = GetHistory(orders).execute(ORDER_NO)[0]
    assert (latest.action, latest.detail) == (Action.PHOTO_REMOVED, "photo 1; decision to check again: ID number")
