"""Find the order number and the panel number on the label of a panel (SIVACON S8), or the order number on a
device label, among the text lines OCR read from one photo.

The panel label (brief, Görsel 2; made-up values):
    7024012345                SIVACON S8      <- order number: 10 digits, starting with 7024 so far
    LOT          : 1
    PANO SIRA    : 002010                     <- running number of the panel, not the panel number
    TEK H. PANO  : 12                         <- panel number (single-line diagram panel)
    TEK H. TIPIK : FCB1
A device can carry the order number too ("Order Number" over "7024012345", e.g. on a 3VA breaker).

Like the other rules: an anchor first ("TEK H. PANO", "Order Number"), the shape of the value second, and
look-alike characters fixed where the format needs digits (the value is then marked as corrected).
"""

import re

from app.adapters.outbound.ocr.label_text import Extraction, Line, compact, fit_template, overlaps_horizontally, union

ORDER_NUMBER_LENGTH = 10
DIGIT_LIKE = "0-9OQDILT|!SB"

ORDER_VALUE = re.compile(rf"(?<![0-9A-Z])([{DIGIT_LIKE}]{{{ORDER_NUMBER_LENGTH}}})(?![0-9A-Z])")
ORDER_ANCHOR = re.compile(r"ORDER\s*N[UO0]|SIPAR[I1İ]S|AUFTRAG")
ORDER_PREFIX = "7024"  # every order number seen so far (brief: "7024 ile başlayan numaralar")

PANEL_ANCHOR = re.compile(r"TEK\s*H\s*[.,]?\s*PAN[O0]")  # "TEK H. PANO"; not "TEK H. TIPIK", not "PANO SIRA"
# The colon before the value is often read as a full-width one ("：3"), mostly before a single digit.
PANEL_VALUE = re.compile(rf"^\s*[:;.：；]?\s*([{DIGIT_LIKE}]{{1,3}})(?![0-9A-Z])")


def _digits(text: str) -> str | None:
    return fit_template(text, "D" * len(text))


# --- order number -------------------------------------------------------------------------------------


def extract_order_number(lines: list[Line]) -> Extraction | None:
    """A standalone 10-digit number; one under or after "Order Number", or starting with 7024, first."""
    found = []
    for line in lines:
        text = line.text.upper()
        for match in ORDER_VALUE.finditer(text):
            raw = match.group(1)
            value = _digits(raw)
            if value is None or value[0] == "0" or sum(c.isdigit() for c in raw) < 6:
                continue  # mostly letters: a word, not a misread number
            extraction = Extraction(value, line.score, line.text, value != raw, line.box)
            found.append((_anchored(line, lines), value.startswith(ORDER_PREFIX), extraction))
    if not found:
        return None
    return max(found, key=lambda x: (x[0], x[1], x[2].score))[2]


def _anchored(line: Line, lines: list[Line]) -> bool:
    """ "Order Number" on the same line, or right above it."""
    if ORDER_ANCHOR.search(line.text.upper()):
        return True
    return any(ORDER_ANCHOR.search(other.text.upper()) and _right_under(line, other) for other in lines)


def _right_under(line: Line, anchor: Line) -> bool:
    gap = line.box[1] - anchor.box[3]
    close = -anchor.height / 2 <= gap <= anchor.height * 1.5
    return line is not anchor and close and overlaps_horizontally(line, anchor)


# --- panel number -------------------------------------------------------------------------------------


def extract_panel_number(lines: list[Line]) -> Extraction | None:
    """The number after "TEK H. PANO", on the same line or the next text on its row."""
    found = []
    for line in lines:
        text = line.text.upper()
        anchor = PANEL_ANCHOR.search(text)
        if anchor is None:
            continue
        if value := _panel_value(text[anchor.end():], line):
            found.append(value)
        elif value := _panel_value_to_the_right(line, lines):
            found.append(value)
    return max(found, key=lambda x: x.score, default=None)


def _panel_value(rest: str, line: Line) -> Extraction | None:
    match = PANEL_VALUE.match(rest)
    if not match:
        return None
    value = _digits(match.group(1))
    if value is None or int(value) < 1:
        return None
    return Extraction(str(int(value)), line.score, line.text, value != match.group(1), line.box)


def _panel_value_to_the_right(anchor: Line, lines: list[Line]) -> Extraction | None:
    """ "TEK H. PANO" and ": 12" read as two lines of one row."""
    for line in sorted(lines, key=lambda x: x.box[0]):
        same_row = abs(line.center_y - anchor.center_y) < max(line.height, anchor.height) * 0.6
        if line is anchor or not same_row or line.box[0] < anchor.box[2] - anchor.height:
            continue
        if found := _panel_value(compact(line.text.upper()), line):
            raw = f"{anchor.text} {line.text}"
            # the value's own confidence: the name only says where the number is, it does not vouch for it
            return Extraction(found.value, found.score, raw, found.corrected, union(anchor, line))
        return None  # the next text on the row is not the number
    return None


def extract_panel_label(lines: list[Line]) -> dict[str, Extraction | None]:
    return {"order_no": extract_order_number(lines), "panel_number": extract_panel_number(lines)}
