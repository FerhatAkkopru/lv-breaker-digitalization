"""The customer's report as a PDF, drawn straight onto A4 pages with reportlab.

The same grid as the Excel workbook (layout.py), drawn as lines and text: no office suite is needed to make
it, so the API's Docker image stays small. What goes into which cell is decided in app.core.domain.report.

The font is Bitstream Vera, which ships with reportlab and has the Turkish letters (İ, ş, ğ) that the PDF
standard fonts lack; it is embedded in the file, so the PDF looks the same on every computer.
"""

from io import BytesIO
from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.adapters.outbound.report.layout import (
    BLOCK_ROWS,
    COLUMN_TITLES,
    GAP,
    GREEN,
    HEADER_LABELS,
    LAST,
    PANEL,
    RED,
    RELAY,
    SECTION,
    SECTION_LABELS,
    SERIAL,
    VALUE,
    VT,
    WIDTHS,
    page_label,
    panel_label,
)
from app.core.domain.report import BLOCKS_PER_PAGE, DRAFT_MARK, LINES_PER_SECTION, PanelBlock, Report, ReportPage

FONT, BOLD = "Vera", "Vera-Bold"
_FONTS = Path(reportlab.__file__).parent / "fonts"

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 28  # points
TITLE_HEIGHT = 24
ROW = 12  # height of every other row, in points
GRID_WIDTH = PAGE_WIDTH - 2 * MARGIN

THIN, THICK = 0.5, 1.2


def _register_fonts() -> None:
    if FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT, _FONTS / "Vera.ttf"))
        pdfmetrics.registerFont(TTFont(BOLD, _FONTS / "VeraBd.ttf"))


def _column_edges() -> dict[int, float]:
    """x of the left edge of every column, and of the right edge of the last one (key LAST + 1)."""
    total = sum(WIDTHS.values())
    edges, x = {}, MARGIN
    for column in range(PANEL, LAST + 1):
        edges[column] = x
        x += GRID_WIDTH * WIDTHS[column] / total
    edges[LAST + 1] = x
    return edges


X = _column_edges()


class PdfReportWriter:
    media_type = "application/pdf"
    extension = "pdf"

    def write(self, report: Report) -> bytes:
        _register_fonts()
        out = BytesIO()
        canvas = Canvas(out, pagesize=A4, pageCompression=1)
        canvas.setTitle(report.file_name)
        canvas.setAuthor("LV Breaker Digitalization")
        for page in report.pages:
            _draw_page(canvas, report, page)
            canvas.showPage()
        canvas.save()
        return out.getvalue()


def _draw_page(canvas: Canvas, report: Report, page: ReportPage) -> None:
    top = PAGE_HEIGHT - MARGIN
    canvas.setStrokeColor(black)

    # title row, with the draft mark
    title_bottom = top - TITLE_HEIGHT
    if report.draft:
        _text(canvas, DRAFT_MARK, X[PANEL], X[LAST + 1], title_bottom, top, size=13, bold=True, color=RED)

    # four header lines: label, value in a box; the page number in a box on the right
    values = (report.order_no, report.customer, report.cubicle_type, report.controlled_by)
    y = title_bottom
    for label, value in zip(HEADER_LABELS, values, strict=True):
        _text(canvas, label, X[PANEL] + 2, X[SERIAL], y - ROW, y, size=6.5, bold=True, align="left")
        _cell(canvas, X[SERIAL], X[RELAY], y - ROW, y)
        _text(canvas, value, X[SERIAL], X[RELAY], y - ROW, y, size=6.5)
        y -= ROW
    _cell(canvas, X[RELAY], X[LAST + 1], y, title_bottom)
    _text(canvas, page_label(page.number, report.page_count), X[RELAY], X[LAST + 1], y, title_bottom, size=6.5)

    # spacer and column titles
    y -= ROW
    titles_bottom = y - 2 * ROW
    for column, text in COLUMN_TITLES.items():
        left = SECTION if column == VALUE else column
        right = _next(column)
        _cell(canvas, X[left], X[right], titles_bottom, y)
        _text(canvas, text, X[left], X[right], titles_bottom, y, size=6.5, bold=True, vertical=column == SERIAL)
    _cell(canvas, X[GAP], X[VT], titles_bottom, y)  # the narrow column between CT and VT has no title
    _frame(canvas, titles_bottom, top)

    # seven blocks
    y = titles_bottom
    for index in range(BLOCKS_PER_PAGE):
        block = page.blocks[index] if index < len(page.blocks) else None
        _draw_block(canvas, block, y)
        y -= BLOCK_ROWS * ROW


def _draw_block(canvas: Canvas, block: PanelBlock | None, top: float) -> None:
    bottom = top - BLOCK_ROWS * ROW
    middle = top - LINES_PER_SECTION * ROW

    _cell(canvas, X[PANEL], X[SECTION], bottom, top)
    if block:
        _text(canvas, panel_label(block.label), X[PANEL], X[SECTION], bottom, top, size=9, bold=True)
    for label, (low, high) in zip(SECTION_LABELS, ((middle, top), (bottom, middle)), strict=True):
        _cell(canvas, X[SECTION], X[VALUE], low, high)
        _text(canvas, label, X[SECTION], X[VALUE], low, high, size=6, bold=True, vertical=True)

    if block is not None and block.note is not None:
        _cell(canvas, X[VALUE], X[LAST + 1], bottom, top)
        _text(canvas, block.note, X[VALUE], X[LAST + 1], bottom, top, size=7, bold=True)
    else:
        lines = (block.device.rating_lines + block.device.mlfb_lines) if block and block.device else ("",) * BLOCK_ROWS
        for offset, line in enumerate(lines):
            high = top - offset * ROW
            low = high - ROW
            if offset == LINES_PER_SECTION and block and block.device and block.device.id_confirmed:
                canvas.setFillColor(HexColor(f"#{GREEN}"))
                canvas.rect(X[VALUE], low, X[SERIAL] - X[VALUE], ROW, stroke=0, fill=1)
            for column in range(VALUE, LAST + 1):
                _cell(canvas, X[column], X[column + 1], low, high)
            _text(canvas, line, X[VALUE], X[SERIAL], low, high, size=6.5, bold=True)
    _frame(canvas, bottom, top)


def _next(column: int) -> int:
    """The column after a title's cell; the MLFB title spans the section and the value column."""
    return SERIAL if column == VALUE else column + 1


def _cell(canvas: Canvas, left: float, right: float, bottom: float, top: float) -> None:
    canvas.setLineWidth(THIN)
    canvas.rect(left, bottom, right - left, top - bottom, stroke=1, fill=0)


def _frame(canvas: Canvas, bottom: float, top: float) -> None:
    canvas.setLineWidth(THICK)
    canvas.rect(X[PANEL], bottom, X[LAST + 1] - X[PANEL], top - bottom, stroke=1, fill=0)


def _text(
    canvas: Canvas,
    text: str,
    left: float,
    right: float,
    bottom: float,
    top: float,
    *,
    size: float,
    bold: bool = False,
    align: str = "center",
    vertical: bool = False,
    color: str | None = None,
) -> None:
    """Text centred in a cell, one line per "\\n", made smaller until it fits; turned up when vertical."""
    if not text:
        return
    font = BOLD if bold else FONT
    lines = text.split("\n")
    room = (top - bottom if vertical else right - left) - 3
    while size > 4 and max(pdfmetrics.stringWidth(line, font, size) for line in lines) > room:
        size -= 0.25
    leading = size * 1.15

    canvas.saveState()
    canvas.setFillColor(HexColor(f"#{color}") if color else black)
    canvas.setFont(font, size)
    centre_x, centre_y = (left + right) / 2, (bottom + top) / 2
    if vertical:
        canvas.translate(centre_x, centre_y)
        canvas.rotate(90)
        centre_x = centre_y = 0
    first = centre_y + (len(lines) - 1) * leading / 2 - size * 0.35
    for index, line in enumerate(lines):
        baseline = first - index * leading
        if align == "left":
            canvas.drawString(left, baseline, line)
        else:
            canvas.drawCentredString(centre_x, baseline, line)
    canvas.restoreState()
