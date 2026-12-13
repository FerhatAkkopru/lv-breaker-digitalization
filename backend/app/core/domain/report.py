"""The customer's report (the "PL" list): what goes where, decided once for every output format.

The customer fills a fixed sheet: a header (order, customer, cubicle type, who checked it) and pages of
seven panel blocks. A block is one device. A circuit breaker (values made up):

    PANEL NO:1 | No & Rating | QA1                 <- yellow label, first line, without its dash
               |             | ABC01               <- yellow label, second line, without its dash
               |             | 1000A               <- rated current
               |             |
               | MLFB        | OE/123456789012     <- ID number (green when a person confirmed it)
               |             | 3WA1110-3AE02-1AA0  <- MLFB
               |             | Z A12 B34           <- option codes after "Z "
               |             |

A current transformer fills the same block with its yellow label and ratio (No & Rating) and its serial
number (first MLFB line, green when confirmed); a voltage transformer with its yellow label and serial
number. The sample sheet holds only breakers, so where transformers go is an assumption to confirm.

This module turns an order into those pages and lines. The Excel and the PDF writer only draw them, so the
two files can never disagree, and every printing rule is tested here without a spreadsheet or a PDF library.

A report can be asked for before the order is finished. It is then a draft: every page says so, and a
device that is not approved yet shows no values, only that it waits for approval. Only approved values
are ever printed.
"""

from dataclasses import dataclass

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order
from app.core.domain.fields import FieldStatus

BLOCKS_PER_PAGE = 7  # as on the customer's sheet
LINES_PER_SECTION = 4  # "No & Rating" and "MLFB" have four lines each; the last one stays empty

NO_DEVICES_NOTE = "PRİMER LİSTEYE YAZILACAK CİHAZ YOKTUR."  # the customer's own wording
WAITING_NOTE = "ONAY BEKLİYOR / WAITING FOR APPROVAL"
NO_DEVICE_YET_NOTE = "CİHAZ EKLENMEDİ / NO DEVICE ADDED YET"
DRAFT_MARK = "TASLAK / DRAFT"


@dataclass(frozen=True)
class DeviceBlock:
    """The values of one approved device, line by line, as they are printed."""

    rating_lines: tuple[str, ...]  # always LINES_PER_SECTION lines, empty strings where nothing is printed
    mlfb_lines: tuple[str, ...]  # always LINES_PER_SECTION lines; the first is the identifying number
    id_confirmed: bool  # a person checked the identifying number (ID or serial): its cell is green


@dataclass(frozen=True)
class PanelBlock:
    """One block of the sheet: a panel label and either a breaker's values or a note across the block."""

    label: str  # "PANEL NO:1"; repeated when a panel holds more than one breaker
    device: DeviceBlock | None = None
    note: str | None = None  # printed across the whole block instead of values


@dataclass(frozen=True)
class ReportPage:
    number: int  # from 1
    blocks: tuple[PanelBlock, ...]  # at most BLOCKS_PER_PAGE; the writers draw the rest as empty blocks


@dataclass(frozen=True)
class Report:
    order_no: str
    customer: str
    cubicle_type: str
    controlled_by: str  # the people who approved the devices, e.g. "ali, ayse"
    draft: bool  # the order is not ready for the report yet
    pages: tuple[ReportPage, ...]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def file_name(self) -> str:
        """Without extension, as the customer names the list: 7024064429_PL (_DRAFT while not final)."""
        return f"{self.order_no}_PL" + ("_DRAFT" if self.draft else "")


def build_report(order: Order) -> Report:
    blocks = [block for number in sorted(order.panels) for block in _panel_blocks(order, number)]
    pages = tuple(
        ReportPage(index + 1, tuple(blocks[start : start + BLOCKS_PER_PAGE]))
        for index, start in enumerate(range(0, max(len(blocks), 1), BLOCKS_PER_PAGE))
    )
    approvers = sorted({d.approved_by for p in order.panels.values() for d in p.devices if d.approved_by})
    return Report(
        order_no=order.order_no,
        customer=order.customer,
        cubicle_type=order.cubicle_type,
        controlled_by=", ".join(approvers),
        draft=not order.is_ready_for_report,
        pages=pages,
    )


def _panel_blocks(order: Order, number: int) -> list[PanelBlock]:
    panel = order.panels[number]
    label = f"PANEL NO:{number}"
    if panel.no_devices:
        return [PanelBlock(label, note=NO_DEVICES_NOTE)]
    if not panel.devices:
        return [PanelBlock(label, note=NO_DEVICE_YET_NOTE)]  # only in a draft: such a panel is not complete
    return [
        PanelBlock(label, device=_device_block(device)) if device.is_approved else PanelBlock(label, note=WAITING_NOTE)
        for device in panel.devices
    ]


def _device_block(device: Device) -> DeviceBlock:
    def value(name: str) -> str:
        return device.fields[name].value or ""

    label = list(yellow_label_lines(value("yellow_label")))
    if device.device_type is DeviceType.CIRCUIT_BREAKER:
        options = value("mlfb_options")
        rating = [*label, value("in_rating")]
        mlfb, identity = [value("id_no"), value("mlfb"), f"Z {options}" if options else ""], "id_no"
    elif device.device_type is DeviceType.CURRENT_TRANSFORMER:
        rating, mlfb, identity = [*label, value("ratio")], [value("serial_no")], "serial_no"
    else:  # a voltage transformer
        rating, mlfb, identity = label, [value("serial_no")], "serial_no"
    return DeviceBlock(
        rating_lines=_pad(rating),
        mlfb_lines=_pad(mlfb),
        id_confirmed=device.fields[identity].status is FieldStatus.CONFIRMED,
    )


def yellow_label_lines(value: str) -> tuple[str, str]:
    """"-QA1 / -ABC01" -> ("QA1", "ABC01"): one line per part, without the leading dash, as on the sheet.

    A label with more than two parts keeps the rest on the second line, so nothing is lost; one with a
    single part leaves the second line empty.
    """
    parts = [part.strip().lstrip("-").strip() for part in value.split("/")] if value.strip() else []
    first = parts[0] if parts else ""
    second = " / ".join(parts[1:])
    return first, second


def _pad(lines: list[str]) -> tuple[str, ...]:
    return tuple(lines + [""] * (LINES_PER_SECTION - len(lines)))[:LINES_PER_SECTION]
