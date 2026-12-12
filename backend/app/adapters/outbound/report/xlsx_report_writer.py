"""The customer's report as an Excel workbook, drawn like the customer's own sheet.

One worksheet, one printed page per report page: the header, the column titles and seven panel blocks of
eight rows each, with a page break after every page. What goes into which cell is decided in
app.core.domain.report; this module only draws.

Every value is written as text. A cell that starts with =, +, - or @ would otherwise be a formula when the
file is opened (formula injection, OWASP), and values here come from photos and from people.
"""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.worksheet import Worksheet

from app.core.domain.report import (
    BLOCKS_PER_PAGE,
    DRAFT_MARK,
    LINES_PER_SECTION,
    PanelBlock,
    Report,
    ReportPage,
)

# Columns as on the customer's sheet.
PANEL, SECTION, VALUE, SERIAL, CT, GAP, VT, RELAY = range(1, 9)
LAST = RELAY
WIDTHS = {PANEL: 12, SECTION: 5, VALUE: 26, SERIAL: 6, CT: 17, GAP: 5, VT: 17, RELAY: 21}

HEADER_ROWS = 7  # title, four header lines, a spacer, the column titles
BLOCK_ROWS = 2 * LINES_PER_SECTION
PAGE_ROWS = HEADER_ROWS + BLOCKS_PER_PAGE * BLOCK_ROWS

ROW_HEIGHT = 12.75  # points
PRINT_SCALE = 85  # percent: header and seven blocks fit an A4 page with room to spare

GREEN = PatternFill("solid", fgColor="92D050")  # the customer's green for a checked ID
THIN = Side(style="thin")
MEDIUM = Side(style="medium")
BOLD = Font(name="Arial", size=8, bold=True)
NORMAL = Font(name="Arial", size=8)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center")
VERTICAL = Alignment(horizontal="center", vertical="center", text_rotation=90, wrap_text=True)

HEADER_LABELS = ("Sip No / Order No:", "Müşteri / Customer :", "Pano Tipi / Cubicle Type:", "Kontrol Eden / Controlled by:")
COLUMN_TITLES = {
    PANEL: "Panel No",
    VALUE: "MLFB",
    SERIAL: "Serial",
    CT: "CT\nL1-L2-L3",
    VT: "VT\nL1-L2-L3",
    RELAY: "Relay No/ Sayaç No",
}


class XlsxReportWriter:
    media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    extension = "xlsx"

    def write(self, report: Report) -> bytes:
        book = Workbook()
        sheet = book.active
        sheet.title = "PL"
        for column, width in WIDTHS.items():
            sheet.column_dimensions[_letter(column)].width = width
        # One report page on one A4 sheet: fixed row heights and a fixed scale, so the page breaks below
        # fall where the customer's do in every spreadsheet program.
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.orientation = "portrait"
        sheet.page_setup.scale = PRINT_SCALE
        sheet.page_margins.top = sheet.page_margins.bottom = 0.4
        sheet.page_margins.left = sheet.page_margins.right = 0.4
        sheet.print_options.horizontalCentered = True

        for page in report.pages:
            top = (page.number - 1) * PAGE_ROWS + 1
            _draw_header(sheet, top, report, page)
            for index in range(BLOCKS_PER_PAGE):
                block = page.blocks[index] if index < len(page.blocks) else None
                _draw_block(sheet, top + HEADER_ROWS + index * BLOCK_ROWS, block)
            if page.number < report.page_count:
                sheet.row_breaks.append(Break(id=top + PAGE_ROWS - 1))

        out = BytesIO()
        book.save(out)
        return out.getvalue()


def _draw_header(sheet: Worksheet, top: int, report: Report, page: ReportPage) -> None:
    for row in range(top, top + HEADER_ROWS):
        sheet.row_dimensions[row].height = ROW_HEIGHT
    sheet.row_dimensions[top].height = 30
    title = _merge(sheet, top, PANEL, top, LAST)
    if report.draft:
        _text(title, DRAFT_MARK, Font(name="Arial", size=14, bold=True, color="C00000"), CENTER)

    values = (report.order_no, report.customer, report.cubicle_type, report.controlled_by)
    for offset, (label, value) in enumerate(zip(HEADER_LABELS, values, strict=True)):
        row = top + 1 + offset
        _text(_merge(sheet, row, PANEL, row, VALUE), label, BOLD, LEFT)
        _text(_merge(sheet, row, SERIAL, row, VT), value, NORMAL, CENTER)
        _grid(sheet, row, row, SERIAL, VT)
    _text(_merge(sheet, top + 1, RELAY, top + 4, RELAY), f"Page: {page.number} /{report.page_count}", NORMAL, CENTER)
    _grid(sheet, top + 1, top + 4, RELAY, RELAY)

    titles = top + HEADER_ROWS - 1
    sheet.row_dimensions[titles].height = 24
    _merge(sheet, titles, SECTION, titles, VALUE)
    for column, text in COLUMN_TITLES.items():
        cell = sheet.cell(titles, column if column != VALUE else SECTION)
        _text(cell, text, BOLD, VERTICAL if column == SERIAL else CENTER)
    _grid(sheet, titles, titles, PANEL, LAST)
    _frame(sheet, top, top + HEADER_ROWS - 1)


def _draw_block(sheet: Worksheet, top: int, block: PanelBlock | None) -> None:
    rating, mlfb = top, top + LINES_PER_SECTION
    bottom = top + BLOCK_ROWS - 1
    for row in range(top, bottom + 1):
        sheet.row_dimensions[row].height = ROW_HEIGHT
    _grid(sheet, top, bottom, PANEL, LAST)
    _text(_merge(sheet, top, PANEL, bottom, PANEL), _panel_label(block), Font(name="Arial", size=11, bold=True), CENTER)
    _text(_merge(sheet, rating, SECTION, mlfb - 1, SECTION), "No &\nRating", BOLD, VERTICAL)
    _text(_merge(sheet, mlfb, SECTION, bottom, SECTION), "MLFB", BOLD, VERTICAL)

    if block is not None and block.note is not None:
        _text(_merge(sheet, top, VALUE, bottom, LAST), block.note, BOLD, CENTER)
    elif block is not None and block.device is not None:
        for offset, line in enumerate(block.device.rating_lines):
            _text(sheet.cell(rating + offset, VALUE), line, BOLD, CENTER)
        for offset, line in enumerate(block.device.mlfb_lines):
            _text(sheet.cell(mlfb + offset, VALUE), line, BOLD, CENTER)
        if block.device.id_confirmed:
            sheet.cell(mlfb, VALUE).fill = GREEN

    _frame(sheet, top, bottom)


def _panel_label(block: PanelBlock | None) -> str:
    """"PANEL NO:12" -> "PANEL\nNO:12", broken like on the customer's sheet."""
    return block.label.replace(" ", "\n", 1) if block else ""


def _merge(sheet: Worksheet, top: int, left: int, bottom: int, right: int) -> Cell:
    if (top, left) != (bottom, right):
        sheet.merge_cells(start_row=top, start_column=left, end_row=bottom, end_column=right)
    return sheet.cell(top, left)


def _text(cell: Cell, value: str, font: Font, alignment: Alignment) -> None:
    """Write a value that is shown as typed: never a formula, whatever it starts with."""
    cell.value = value
    cell.data_type = "s"
    if value[:1] in ("=", "+", "-", "@"):
        cell.quotePrefix = True  # Excel keeps it text even after someone edits the cell
    cell.font = font
    cell.alignment = alignment


def _grid(sheet: Worksheet, top: int, bottom: int, left: int, right: int) -> None:
    """Thin lines around every cell of the range (merged cells keep them on their outer edge)."""
    for row in range(top, bottom + 1):
        for column in range(left, right + 1):
            sheet.cell(row, column).border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _frame(sheet: Worksheet, top: int, bottom: int) -> None:
    """A medium frame around rows top..bottom across the whole width, keeping the lines inside."""
    for row in range(top, bottom + 1):
        for column in range(PANEL, LAST + 1):
            cell = sheet.cell(row, column)
            old = cell.border
            cell.border = Border(
                left=MEDIUM if column == PANEL else old.left,
                right=MEDIUM if column == LAST else old.right,
                top=MEDIUM if row == top else old.top,
                bottom=MEDIUM if row == bottom else old.bottom,
            )


def _letter(column: int) -> str:
    return "ABCDEFGH"[column - 1]
