"""Find the circuit breaker fields among the text lines OCR read from one photo.

Input : the OCR lines of one photo (text, confidence, box).
Output: for every field an Extraction (value, score, raw text, corrected flag, box) or None.

Moved here from experiments/evaluation/extract.py, where these rules were measured against
hand-written labels (PaddleOCR: 32 of 33 fields right). The only change is that every result
also carries the box it was read from, so the field can be cropped for a second opinion.

The rules are based on documented formats, not on specific values:
  - 3WA product code (MLFB): 3WA + 4 digits - digit, 2 letters, 2 digits - digit, 2 letters, digit
  - ID number              : OE/ + 12 digits
  - Rated current (In)     : "In" / "In max" followed by a value in amperes
  - Yellow label           : two reference designators (IEC 81346), first line -QA<n>
  - MLFB options           : "Z=" followed by codes of one letter and two digits

OCR engines often confuse look-alike characters (O/0, I/1, S/5, B/8). When a format tells us
a position must be a digit or a letter, we fix the character and mark the value as corrected,
so the user can be asked to check it.

Fixing confused characters is OCR knowledge, so it lives in this adapter. Whether a value is
valid is business knowledge and stays in the core (app.core.domain.formats); the templates
below are taken from there, so both always agree.
"""

import re

from app.adapters.outbound.ocr.label_text import (  # noqa: F401 - Box, Line, fit_template: used by the tests too
    DASH_LIKE,
    DIGITS,
    Box,
    Extraction,
    Line,
    compact,
    fit_template,
    overlaps_horizontally,
    same_row,
    union,
)
from app.core.domain.formats import MLFB_3WA_TEMPLATE, OPTION_CODE_TEMPLATE

ID_SEPARATORS = "/I1L|\\"

# Templates: D = digit, L = letter, any other character must appear as it is
MLFB_TEMPLATE = MLFB_3WA_TEMPLATE
ID_DIGITS_TEMPLATE = "D" * 12
SECOND_LINE_TEMPLATES = ("LLDD", "LLLDD", "LLLLDD")

IN_INLINE = re.compile(r"(?<![A-Z])[I1L|]N\s*(?:MAX|MAR|MA)?\s*([0-9OQDIL|T!SB]{3,4})\s*A(?![A-Z])")
IN_ANCHOR = re.compile(r"^[I1L|]N\s*(?:MAX)?$")
IN_VALUE = re.compile(r"^([0-9OQDIL|T!SB]{3,4})\s*A$")
YELLOW_FIRST_LINE = re.compile(r"^Q[A4][0-9IL|]{1,2}$")
OPTIONS_PREFIX = re.compile(r"^[Z2]\s*[=\-~_]\s*")


def extract_mlfb(lines: list[Line]) -> Extraction | None:
    for line in lines:
        text = compact(line.text)
        for match in re.finditer("3WA", text):
            candidate = text[match.start():match.start() + len(MLFB_TEMPLATE)]
            value = fit_template(candidate, MLFB_TEMPLATE)
            if value:
                return Extraction(value, line.score, line.text, corrected=value != candidate, box=line.box)
    return None


def _id_digits(rest: str) -> str | None:
    """Read the 12 digits after 'OE', with or without a separator (often misread as I or 1)."""
    def continues_with_digit(position: int) -> bool:
        return len(rest) > position and rest[position] in DIGITS

    if rest[:1] and rest[0] in ID_SEPARATORS:
        digits = fit_template(rest[1:13], ID_DIGITS_TEMPLATE)
        if digits and not continues_with_digit(13):
            return digits
    digits = fit_template(rest[:12], ID_DIGITS_TEMPLATE)
    if digits and not continues_with_digit(12):
        return digits
    return None


def extract_id(lines: list[Line]) -> Extraction | None:
    for line in lines:
        text = compact(line.text)
        for match in re.finditer(r"[O0Q]E", text):
            digits = _id_digits(text[match.end():])
            if digits:
                value = f"OE/{digits}"
                return Extraction(value, line.score, line.text, corrected=value not in text, box=line.box)
    return None


def extract_in_rating(lines: list[Line]) -> Extraction | None:
    # Case 1: "In max 1000 A" on one line
    for line in lines:
        match = IN_INLINE.search(line.text.upper())
        if match:
            raw_digits = match.group(1)
            digits = fit_template(raw_digits, "D" * len(raw_digits))
            if digits:
                return Extraction(
                    f"{digits}A", line.score, line.text, corrected=digits != raw_digits, box=line.box
                )

    # Case 2: "In max" and "1000A" in separate boxes on the same row
    for anchor in lines:
        if not IN_ANCHOR.match(anchor.text.upper().strip()):
            continue
        to_the_right = [
            line for line in lines
            if line is not anchor and same_row(anchor, line) and line.box[0] >= anchor.box[2] - anchor.height
        ]
        for line in sorted(to_the_right, key=lambda l: l.box[0]):
            match = IN_VALUE.match(line.text.upper().strip())
            if match:
                raw_digits = match.group(1)
                digits = fit_template(raw_digits, "D" * len(raw_digits))
                if digits:
                    return Extraction(
                        f"{digits}A",
                        min(anchor.score, line.score),
                        f"{anchor.text} {line.text}",
                        corrected=digits != raw_digits,
                        box=union(anchor, line),
                    )
    return None


def _strip_dash(text: str) -> str:
    return compact(text).lstrip(DASH_LIKE)


def _fit_second_line(text: str) -> str | None:
    for template in SECOND_LINE_TEMPLATES:
        value = fit_template(text, template)
        if value:
            return value
    return None


def extract_yellow_label(lines: list[Line]) -> Extraction | None:
    for anchor in lines:
        first = _strip_dash(anchor.text)
        if not YELLOW_FIRST_LINE.match(first):
            continue
        first_digits = fit_template(first[2:], "D" * len(first[2:]))
        if not first_digits:
            continue

        below = [
            line for line in lines
            if line is not anchor
            and 0 < line.center_y - anchor.center_y < anchor.height * 2.5
            and overlaps_horizontally(anchor, line)
        ]
        for line in sorted(below, key=lambda l: l.center_y):
            second = _fit_second_line(_strip_dash(line.text))
            if second:
                value = f"-QA{first_digits} / -{second}"
                raw = f"{anchor.text} / {line.text}"
                return Extraction(
                    value,
                    min(anchor.score, line.score),
                    raw,
                    corrected=compact(value) != compact(raw),
                    box=union(anchor, line),
                )
    return None


def extract_mlfb_options(lines: list[Line]) -> Extraction | None:
    for line in lines:
        upper = line.text.upper().strip()
        prefix = OPTIONS_PREFIX.match(upper)
        if not prefix:
            continue

        # Some engines split the codes into several boxes on the same row: join them
        row = [line]
        to_the_right = sorted(
            (l for l in lines if l is not line and same_row(line, l) and l.box[0] > line.box[0]),
            key=lambda l: l.box[0],
        )
        for candidate in to_the_right:
            if candidate.box[0] - row[-1].box[2] > line.height * 3:
                break
            row.append(candidate)

        raw = " ".join(l.text for l in row)
        tokens = (upper[prefix.end():] + " " + " ".join(l.text.upper() for l in row[1:])).split()
        codes = [fit_template(token, OPTION_CODE_TEMPLATE) for token in tokens]
        if codes and all(codes):
            value = " ".join(codes)
            return Extraction(
                value,
                min(l.score for l in row),
                raw,
                corrected="".join(codes) not in compact(raw),
                box=union(*row),
            )
    return None


def extract_all(lines: list[Line]) -> dict[str, Extraction | None]:
    return {
        "mlfb": extract_mlfb(lines),
        "mlfb_options": extract_mlfb_options(lines),
        "id_no": extract_id(lines),
        "in_rating": extract_in_rating(lines),
        "yellow_label": extract_yellow_label(lines),
    }


def fit_answer(name: str, text: str) -> str | None:
    """A value given as plain text (the vision LLM's answer) fitted to the field's format with the same
    character fixes as OCR text: "3WA1110-3AE02-1AAO" -> "...-1AA0", "-QA1 / ABC01" -> "-QA1 / -ABC01".
    None if it cannot be made to fit; the caller then keeps the text as it was, for a person to judge."""
    text = text.strip()
    if not text:
        return None
    if name == "in_rating":
        match = IN_VALUE.match(compact(text)) or IN_INLINE.search(text.upper())
        digits = fit_template(match.group(1), "D" * len(match.group(1))) if match else None
        return f"{digits}A" if digits else None
    if name == "yellow_label":
        parts = [part for part in text.split("/") if part.strip()]
        lines = [Line(part, 1.0, (0, 20 * row, 100, 20 * row + 10)) for row, part in enumerate(parts)]
        found = extract_yellow_label(lines)
    elif name == "mlfb_options":
        prefixed = text if OPTIONS_PREFIX.match(text.upper()) else f"Z= {text}"
        found = extract_mlfb_options([Line(prefixed, 1.0, (0, 0, 100, 10))])
    elif name == "mlfb":
        found = extract_mlfb([Line(text, 1.0, (0, 0, 100, 10))])
    elif name == "id_no":
        found = extract_id([Line(text, 1.0, (0, 0, 100, 10))])
    else:
        return None
    return found.value if found else None
