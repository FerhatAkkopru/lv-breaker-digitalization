"""The customer's report layout, built from an order. All values are made up."""

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order
from app.core.domain.fields import Reading, Source
from app.core.domain.report import (
    BLOCKS_PER_PAGE,
    NO_DEVICE_YET_NOTE,
    NO_DEVICES_NOTE,
    WAITING_NOTE,
    build_report,
    yellow_label_lines,
)

ORDER_NO = "1234567890"

VALUES = {
    "mlfb": "3WA1234-5AB67-8CD9",
    "mlfb_options": "A12 B34",
    "id_no": "OE/123456789012",
    "in_rating": "1000A",
    "yellow_label": "-QA1 / -ABC01",
}


def device(*, approved_by: str | None = "ali", values=None, id_by_person=True) -> Device:
    """A breaker with every field decided; the ID by a person or read reliably by OCR."""
    d = Device(DeviceType.CIRCUIT_BREAKER)
    for name, value in (VALUES | (values or {})).items():
        if name == "id_no" and not id_by_person:
            d.add_reading(name, Reading(value, Source.OCR, confidence=0.99))
        else:
            d.confirm_field(name, value, "ali")
    if approved_by:
        d.approve(approved_by)
    return d


def order(**panels) -> Order:
    """order(p1=[device()], p2="empty", p3=[]) -> panels 1, 2 (marked as having no devices) and 3."""
    o = Order(ORDER_NO, customer="Demo Customer", cubicle_type="S8 SIVACON")
    for key, devices in panels.items():
        panel = o.add_panel(int(key[1:]))
        if devices == "empty":
            panel.mark_no_devices()
        else:
            for d in devices:
                panel.add_device(d)
    return o


def blocks(report):
    return [block for page in report.pages for block in page.blocks]


# --- one block -------------------------------------------------------------


def test_a_breaker_is_printed_as_on_the_customers_sheet():
    report = build_report(order(p1=[device()]))

    block = blocks(report)[0]
    assert block.label == "PANEL NO:1"
    assert block.device.rating_lines == ("QA1", "ABC01", "1000A", "")
    assert block.device.mlfb_lines == ("OE/123456789012", "3WA1234-5AB67-8CD9", "Z A12 B34", "")
    assert block.note is None


def transformer(kind: DeviceType, values: dict[str, str]) -> Device:
    d = Device(kind)
    for name, value in values.items():
        d.confirm_field(name, value, "ali")
    d.approve("ali")
    return d


def test_a_current_transformer_fills_the_block_with_its_label_ratio_and_serial_number():
    ct = transformer(
        DeviceType.CURRENT_TRANSFORMER, {"ratio": "1000/5A", "serial_no": "12/345678", "yellow_label": "-AB 1 2 / -123"}
    )

    block = blocks(build_report(order(p1=[ct])))[0]

    assert block.device.rating_lines == ("AB 1 2", "123", "1000/5A", "")
    assert block.device.mlfb_lines == ("12/345678", "", "", "")
    assert block.device.id_confirmed  # the serial number, checked by a person


def test_a_voltage_transformer_prints_its_label_and_serial_number():
    vt = transformer(DeviceType.VOLTAGE_TRANSFORMER, {"serial_no": "2026-123456", "yellow_label": "-TB12"})

    block = blocks(build_report(order(p1=[vt])))[0]

    assert block.device.rating_lines == ("TB12", "", "", "")
    assert block.device.mlfb_lines == ("2026-123456", "", "", "")


def test_without_option_codes_the_z_line_stays_empty():
    d = Device(DeviceType.CIRCUIT_BREAKER)
    for name, value in VALUES.items():
        d.confirm_field(name, None if name == "mlfb_options" else value, "ali")
    d.approve("ali")

    assert blocks(build_report(order(p1=[d])))[0].device.mlfb_lines[2] == ""


def test_the_id_is_green_only_when_a_person_confirmed_it():
    report = build_report(order(p1=[device()], p2=[device(id_by_person=False)]))

    assert [b.device.id_confirmed for b in blocks(report)] == [True, False]


@pytest.mark.parametrize(
    ("label", "lines"),
    [
        ("-QA1 / -ABC01", ("QA1", "ABC01")),
        ("-QA12/-ABC02", ("QA12", "ABC02")),
        ("-QA1", ("QA1", "")),
        ("-QA1 / -AB01 / -X1", ("QA1", "AB01 / X1")),  # nothing is lost
        ("", ("", "")),
    ],
)
def test_the_yellow_label_is_printed_without_dashes_one_part_per_line(label, lines):
    assert yellow_label_lines(label) == lines


# --- panels ----------------------------------------------------------------


def test_panels_come_in_number_order_and_each_breaker_gets_its_own_block():
    report = build_report(order(p2=[device()], p1=[device(), device()]))

    assert [b.label for b in blocks(report)] == ["PANEL NO:1", "PANEL NO:1", "PANEL NO:2"]


def test_a_panel_without_devices_carries_the_customers_note():
    report = build_report(order(p1="empty"))

    assert blocks(report)[0].note == NO_DEVICES_NOTE
    assert blocks(report)[0].device is None


# --- pages -----------------------------------------------------------------


def test_seven_blocks_fill_a_page_and_the_eighth_starts_the_next():
    o = order(**{f"p{n}": [device()] for n in range(1, BLOCKS_PER_PAGE + 2)})

    report = build_report(o)

    assert report.page_count == 2
    assert [len(page.blocks) for page in report.pages] == [BLOCKS_PER_PAGE, 1]
    assert [page.number for page in report.pages] == [1, 2]


def test_an_order_without_panels_still_has_one_empty_page():
    report = build_report(order())

    assert report.page_count == 1
    assert report.pages[0].blocks == ()
    assert report.draft


# --- header ----------------------------------------------------------------


def test_the_header_names_the_order_and_who_approved_the_devices():
    report = build_report(order(p1=[device(approved_by="ayse")], p2=[device(approved_by="ali")], p3=[device()]))

    assert (report.order_no, report.customer, report.cubicle_type) == (ORDER_NO, "Demo Customer", "S8 SIVACON")
    assert report.controlled_by == "ali, ayse"  # each name once, sorted
    assert report.file_name == f"{ORDER_NO}_PL"
    assert not report.draft


# --- drafts ----------------------------------------------------------------


def test_an_unfinished_order_gives_a_draft_without_unapproved_values():
    report = build_report(order(p1=[device()], p2=[device(approved_by=None)], p3=[]))

    assert report.draft
    assert report.file_name == f"{ORDER_NO}_PL_DRAFT"
    approved, waiting, no_device = blocks(report)
    assert approved.device is not None
    assert (waiting.device, waiting.note) == (None, WAITING_NOTE)  # its values are not printed
    assert (no_device.device, no_device.note) == (None, NO_DEVICE_YET_NOTE)
    assert report.controlled_by == "ali"  # only who approved something
