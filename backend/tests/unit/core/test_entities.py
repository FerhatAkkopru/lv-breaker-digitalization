"""Order, panel and device rules. All values are made up."""

from uuid import uuid4

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, DeviceStatus, Order, Panel, Photo, PhotoStatus
from app.core.domain.errors import (
    DeviceAlreadyApproved,
    DeviceBusy,
    DeviceNotFound,
    DeviceNotReviewed,
    DuplicatePanel,
    InvalidOrderNumber,
    InvalidPanelNumber,
    PanelHasDevices,
    PanelMarkedEmpty,
    PanelNotFound,
    UnknownField,
)
from app.core.domain.fields import Reading, Source

STRONG_READINGS = {
    "mlfb": "3WA1234-5AB67-8CD9",
    "mlfb_options": "A12 B34",
    "id_no": "OE/123456789012",
    "in_rating": "1000A",
    "yellow_label": "-QA1 / -ABC01",
}


def breaker() -> Device:
    return Device(DeviceType.CIRCUIT_BREAKER)


def breaker_with_strong_readings(confidence: dict[str, float] | None = None) -> Device:
    """Every field read by OCR with 0.99 confidence, unless overridden per field."""
    confidence = confidence or {}
    device = breaker()
    photo = Photo(uuid4(), "stored-name.jpg")
    device.add_photo(photo)
    for name, value in STRONG_READINGS.items():
        device.add_reading(name, Reading(value, Source.OCR, photo.id, confidence.get(name, 0.99)))
    return device


# --- device ---------------------------------------------------------------


def test_new_device_has_every_field_of_its_type_and_starts_as_draft():
    device = breaker()
    assert list(device.fields) == list(STRONG_READINGS)
    assert device.status is DeviceStatus.DRAFT


def test_device_without_readings_cannot_be_approved():
    with pytest.raises(DeviceNotReviewed) as error:
        breaker().approve("tester")
    assert set(error.value.fields) == set(STRONG_READINGS)


def test_low_confidence_value_blocks_approval_until_a_person_confirms_it():
    device = breaker_with_strong_readings(confidence={"id_no": 0.60})

    with pytest.raises(DeviceNotReviewed) as error:
        device.approve("tester")
    assert error.value.fields == ["id_no"]

    device.confirm_field("id_no", "OE/123456789012", "tester")
    device.approve("tester")
    assert device.status is DeviceStatus.APPROVED


def test_ready_fields_still_need_a_person_to_approve_the_device():
    device = breaker_with_strong_readings()
    assert device.fields_needing_review == []
    assert device.status is DeviceStatus.DRAFT  # nothing is final until approve() is called

    device.approve("tester")
    assert device.status is DeviceStatus.APPROVED
    assert device.approved_by == "tester"


def test_approved_device_cannot_be_changed():
    device = breaker_with_strong_readings()
    device.approve("tester")
    with pytest.raises(DeviceAlreadyApproved):
        device.confirm_field("in_rating", "2000A", "tester")
    with pytest.raises(DeviceAlreadyApproved):
        device.add_photo(Photo(uuid4(), "another.jpg"))


def test_reopened_device_can_be_changed_and_must_be_approved_again():
    device = breaker_with_strong_readings()
    device.approve("tester")
    device.reopen()
    device.confirm_field("in_rating", "2000A", "tester")
    assert device.status is DeviceStatus.DRAFT
    assert device.approved_by is None


def test_unknown_field_raises():
    with pytest.raises(UnknownField):
        breaker().confirm_field("serial_no", "123", "tester")


# --- panel ----------------------------------------------------------------


def test_panel_number_must_be_positive():
    with pytest.raises(InvalidPanelNumber):
        Panel(0)


def test_new_panel_is_not_complete():
    assert not Panel(1).is_complete


def test_panel_marked_empty_is_complete():
    panel = Panel(1)
    panel.mark_no_devices()
    assert panel.is_complete


def test_panel_with_devices_cannot_be_marked_empty():
    panel = Panel(1)
    panel.add_device(breaker())
    with pytest.raises(PanelHasDevices):
        panel.mark_no_devices()


def test_panel_marked_empty_does_not_accept_devices():
    panel = Panel(1)
    panel.mark_no_devices()
    with pytest.raises(PanelMarkedEmpty):
        panel.add_device(breaker())


def test_panel_is_complete_only_when_every_device_is_approved():
    panel = Panel(1)
    first, second = breaker_with_strong_readings(), breaker_with_strong_readings()
    panel.add_device(first)
    panel.add_device(second)
    first.approve("tester")
    assert not panel.is_complete
    second.approve("tester")
    assert panel.is_complete


# --- order ----------------------------------------------------------------


def test_order_number_is_validated():
    with pytest.raises(InvalidOrderNumber):
        Order("12345")


def test_panels_are_unique_within_an_order():
    order = Order("1234567890")
    order.add_panel(1)
    with pytest.raises(DuplicatePanel):
        order.add_panel(1)


def test_unknown_panel_raises():
    with pytest.raises(PanelNotFound):
        Order("1234567890").panel(9)


def test_order_is_ready_for_report_when_every_panel_is_complete():
    order = Order("1234567890")
    assert not order.is_ready_for_report  # no panels yet

    device = breaker_with_strong_readings()
    order.add_panel(1).add_device(device)
    order.add_panel(2).mark_no_devices()
    assert order.incomplete_panels == [1]
    assert not order.is_ready_for_report

    device.approve("tester")
    assert order.is_ready_for_report


def test_device_is_found_in_any_panel():
    order = Order("1234567890")
    device = breaker()
    order.add_panel(1)
    order.add_panel(2).add_device(device)
    assert order.device(device.id) is device


def test_unknown_device_raises():
    with pytest.raises(DeviceNotFound):
        Order("1234567890").device(uuid4())


# --- removing devices and panels ---------------------------------------------


def order_with(*devices: Device, panel: int = 1) -> Order:
    order = Order("1234567890")
    for device in devices:
        order.panels.setdefault(panel, Panel(panel)).add_device(device)
    order.panels.setdefault(panel, Panel(panel))
    return order


def test_a_draft_device_is_removed_from_its_panel():
    keep, remove = breaker(), breaker()
    order = order_with(keep, remove)

    assert order.remove_device(remove.id) is remove
    assert order.panel(1).devices == [keep]


def test_an_approved_device_must_be_reopened_before_it_is_removed():
    approved = breaker_with_strong_readings()
    approved.approve("ali")
    order = order_with(approved)

    with pytest.raises(DeviceAlreadyApproved):
        order.remove_device(approved.id)
    approved.reopen()
    order.remove_device(approved.id)


@pytest.mark.parametrize("busy", ["photo", "llm"])
def test_a_device_the_worker_may_still_write_to_is_not_removed(busy):
    device = breaker()
    if busy == "photo":
        device.add_photo(Photo(uuid4(), "waiting.jpg", PhotoStatus.PENDING))
    else:
        device.second_opinion_pending = True
    order = order_with(device)

    with pytest.raises(DeviceBusy):
        order.remove_device(device.id)
    with pytest.raises(DeviceBusy):
        order.remove_panel(1)
    assert order.panel(1).devices == [device]  # nothing was taken out


def test_a_panel_is_removed_with_its_devices_all_or_nothing():
    first, second = breaker(), breaker_with_strong_readings()
    order = order_with(first, second)
    second.approve("ali")

    with pytest.raises(DeviceAlreadyApproved):
        order.remove_panel(1)
    assert 1 in order.panels

    second.reopen()
    assert order.remove_panel(1) == [first, second]
    assert order.panels == {}


def test_removing_an_unknown_device_or_panel_raises():
    order = order_with()
    with pytest.raises(DeviceNotFound):
        order.remove_device(uuid4())
    with pytest.raises(PanelNotFound):
        order.remove_panel(9)
