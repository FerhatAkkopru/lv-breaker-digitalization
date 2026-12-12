"""The Excel report: drawn from the report layout, every value as text. Values are made up."""

import zipfile
from io import BytesIO

from openpyxl import load_workbook

from app.adapters.outbound.report.layout import BLOCK_ROWS, HEADER_ROWS, PAGE_ROWS, RELAY, SERIAL, VALUE
from app.adapters.outbound.report.xlsx_report_writer import XlsxReportWriter
from app.core.domain.report import (
    DRAFT_MARK,
    NO_DEVICES_NOTE,
    DeviceBlock,
    PanelBlock,
    Report,
    ReportPage,
)

DEVICE = DeviceBlock(
    rating_lines=("QA1", "ABC01", "1000A", ""),
    mlfb_lines=("OE/123456789012", "3WA1234-5AB67-8CD9", "Z A12 B34", ""),
    id_confirmed=True,
)


def report(*pages: tuple[PanelBlock, ...], draft=False, customer="Demo Customer") -> Report:
    return Report(
        order_no="1234567890",
        customer=customer,
        cubicle_type="S8 SIVACON",
        controlled_by="ali, ayse",
        draft=draft,
        pages=tuple(ReportPage(n + 1, blocks) for n, blocks in enumerate(pages)),
    )


def sheet_of(data: bytes):
    return load_workbook(BytesIO(data)).active


def first_block_row(page: int = 1, block: int = 0) -> int:
    return (page - 1) * PAGE_ROWS + HEADER_ROWS + block * BLOCK_ROWS + 1


def test_header_names_the_order_and_the_page():
    sheet = sheet_of(XlsxReportWriter().write(report((), ())))

    assert sheet.cell(2, 1).value == "Sip No / Order No:"
    assert [sheet.cell(row, SERIAL).value for row in range(2, 6)] == [
        "1234567890", "Demo Customer", "S8 SIVACON", "ali, ayse"
    ]
    assert sheet.cell(2, RELAY).value == "Page: 1 /2"
    assert sheet.cell(PAGE_ROWS + 2, RELAY).value == "Page: 2 /2"
    assert [b.id for b in sheet.row_breaks.brk] == [PAGE_ROWS]  # one break, between the two pages


def test_a_breaker_fills_its_block_line_by_line():
    sheet = sheet_of(XlsxReportWriter().write(report((PanelBlock("PANEL NO:3", device=DEVICE),))))
    top = first_block_row()

    assert sheet.cell(top, 1).value == "PANEL\nNO:3"
    assert [sheet.cell(top + i, VALUE).value for i in range(BLOCK_ROWS)] == [
        "QA1", "ABC01", "1000A", None, "OE/123456789012", "3WA1234-5AB67-8CD9", "Z A12 B34", None
    ]
    assert sheet.cell(top + 4, VALUE).fill.fgColor.rgb.endswith("92D050")  # the confirmed ID is green
    assert sheet.cell(top + 5, VALUE).fill.fgColor.rgb in (None, "00000000")


def test_an_id_no_person_checked_stays_white():
    unchecked = DeviceBlock(DEVICE.rating_lines, DEVICE.mlfb_lines, id_confirmed=False)
    sheet = sheet_of(XlsxReportWriter().write(report((PanelBlock("PANEL NO:1", device=unchecked),))))

    assert sheet.cell(first_block_row() + 4, VALUE).fill.fill_type is None


def test_a_note_spans_the_whole_block():
    sheet = sheet_of(XlsxReportWriter().write(report((PanelBlock("PANEL NO:2", note=NO_DEVICES_NOTE),))))
    top = first_block_row()

    assert sheet.cell(top, VALUE).value == NO_DEVICES_NOTE
    assert f"C{top}:H{top + BLOCK_ROWS - 1}" in {str(r) for r in sheet.merged_cells.ranges}


def test_unused_blocks_are_drawn_empty_and_a_draft_says_so():
    sheet = sheet_of(XlsxReportWriter().write(report((), draft=True)))

    assert sheet.cell(1, 1).value == DRAFT_MARK
    assert sheet.cell(first_block_row(block=6) + BLOCK_ROWS - 1, 2).coordinate  # the seventh block exists
    assert sheet.cell(first_block_row(block=6), 2).value == "No &\nRating"


def test_a_value_that_looks_like_a_formula_stays_text():
    payload = "=HYPERLINK(\"http://example.invalid\",\"x\")"
    data = XlsxReportWriter().write(report((), customer=payload))

    cell = sheet_of(data).cell(3, SERIAL)
    assert (cell.value, cell.data_type) == (payload, "s")
    with zipfile.ZipFile(BytesIO(data)) as xlsx:
        assert "<f>" not in xlsx.read("xl/worksheets/sheet1.xml").decode()  # no formula anywhere
