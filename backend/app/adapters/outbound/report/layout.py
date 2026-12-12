"""The customer's sheet as a grid, shared by the Excel and the PDF writer so both draw the same thing."""

from app.core.domain.report import BLOCKS_PER_PAGE, LINES_PER_SECTION

# Columns as on the customer's sheet, numbered from 1 like spreadsheet columns.
PANEL, SECTION, VALUE, SERIAL, CT, GAP, VT, RELAY = range(1, 9)
LAST = RELAY
WIDTHS = {PANEL: 12, SECTION: 5, VALUE: 26, SERIAL: 6, CT: 17, GAP: 5, VT: 17, RELAY: 21}  # in characters

HEADER_ROWS = 7  # title, four header lines, a spacer, the column titles
BLOCK_ROWS = 2 * LINES_PER_SECTION
PAGE_ROWS = HEADER_ROWS + BLOCKS_PER_PAGE * BLOCK_ROWS

HEADER_LABELS = (
    "Sip No / Order No:",
    "Müşteri / Customer :",
    "Pano Tipi / Cubicle Type:",
    "Kontrol Eden / Controlled by:",
)
COLUMN_TITLES = {
    PANEL: "Panel No",
    VALUE: "MLFB",  # spans the section and the value column
    SERIAL: "Serial",
    CT: "CT\nL1-L2-L3",
    VT: "VT\nL1-L2-L3",
    RELAY: "Relay No/ Sayaç No",
}
SECTION_LABELS = ("No &\nRating", "MLFB")

GREEN = "92D050"  # the customer's green for a checked ID
RED = "C00000"  # the draft mark


def panel_label(label: str) -> str:
    """"PANEL NO:12" -> "PANEL\nNO:12", broken like on the customer's sheet."""
    return label.replace(" ", "\n", 1)


def page_label(number: int, count: int) -> str:
    return f"Page: {number} /{count}"
