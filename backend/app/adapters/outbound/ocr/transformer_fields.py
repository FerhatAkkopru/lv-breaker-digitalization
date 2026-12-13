"""Find the fields of current and voltage transformers among the text lines OCR read from one photo.

Measured on photos of two current transformer makers and one voltage transformer maker (see
docs/reading-and-review.md); the rules follow what the labels print, not specific values:
  - Ratio (current transformer): "Ratio 5000/1 A" on one line, or stacked as a fraction next to an "A":
        A  1250
           ----
           5
  - Serial number: after "S.N", "S/N", "Nr.", "Serial No" or "Seri No", e.g. "S.N12345678", "Nr. 12/345678",
    "Seri No: 2026-123456". A value like 12/345678 is also taken without its anchor (the anchor is often misread).
  - Yellow label: one or two lines starting with a dash, the second right under the first: "-NA",
    "-AB 1 2" over "-12345". Wire markers such as "-TB12.X1:415V" are not labels.

As for breakers, characters that the format says must be digits are fixed (O -> 0, I -> 1) and the value is
then marked as corrected, so a person checks it.
"""

import re

from app.adapters.outbound.ocr.label_text import (
    Extraction,
    Line,
    compact,
    fit_template,
    overlaps_horizontally,
    union,
)

DIGIT_LIKE = "0-9OQDILT|!SB"  # what OCR reads for a digit on these labels

RATIO_INLINE = re.compile(rf"(?<![0-9A-Z])([{DIGIT_LIKE}]{{2,5}})\s*/\s*([15IL|])\s*A(?![A-Z])")
RATIO_ANCHOR = re.compile(r"RAT[I1L]O")
STACKED_PRIMARY = re.compile(rf"^[{DIGIT_LIKE}]{{2,5}}$")
STACKED_SECONDARY = re.compile(r"^[15IL|][-_—]*$")

SERIAL_ANCHOR = re.compile(
    r"(?:(?<![A-Z])S\s*[./]?\s*N[O0]?|N[RO0]\.|N[RO0]:|SER[I1L](?:AL)?\s*N[O0]|SERIAL)\s*[.:°]?\s*"
)
SERIAL_VALUE = re.compile(rf"([{DIGIT_LIKE}]{{2,4}})\s*([/-]?)\s*([{DIGIT_LIKE}]{{4,10}})")
SERIAL_ALONE = re.compile(r"^(\d{2})\s*/\s*(\d{5,8})$")  # e.g. 12/345678 under a misread "Nr."

DESIGNATION = re.compile(r"^-[A-Z0-9]{1,8}(?: [A-Z0-9]{1,4}){0,3}$")


def _digits(text: str) -> str | None:
    return fit_template(text, "D" * len(text))


# --- ratio --------------------------------------------------------------------------------------------


def extract_ratio(lines: list[Line]) -> Extraction | None:
    found = [x for x in (_ratio_inline(line) for line in lines) if x]
    found += _ratio_stacked(lines)
    # an anchored "Ratio ..." first, then the most confident
    return max(found, key=lambda x: (RATIO_ANCHOR.search(x.raw.upper()) is not None, x.score), default=None)


def _ratio_inline(line: Line) -> Extraction | None:
    text = line.text.upper()
    match = RATIO_INLINE.search(text)
    if not match:
        return None
    primary, secondary = _digits(match.group(1)), _digits(match.group(2))
    if not primary or primary[0] == "0" or secondary not in ("1", "5"):
        return None
    value = f"{primary}/{secondary}A"
    corrected = f"{match.group(1)}/{match.group(2)}" != f"{primary}/{secondary}"
    return Extraction(value, line.score, line.text, corrected, line.box)


def _ratio_stacked(lines: list[Line]) -> list[Extraction]:
    """1250 over 5, with "A" on the left between them: the fraction printed on some labels."""
    found = []
    for top in lines:
        if not STACKED_PRIMARY.match(compact(top.text)):
            continue
        for bottom in lines:
            text = compact(bottom.text)
            gap = bottom.box[1] - top.box[3]
            if bottom is top or not STACKED_SECONDARY.match(text):
                continue
            if not -top.height / 2 <= gap <= top.height * 1.5:
                continue  # the secondary stands right under the primary
            if abs(bottom.box[0] - top.box[0]) > top.height * 1.5:
                continue  # the secondary starts under the primary
            unit = next((a for a in lines if compact(a.text) == "A" and _left_between(a, top, bottom)), None)
            if unit is None:
                continue
            primary, secondary = _digits(compact(top.text)), _digits(text[0])
            if not primary or primary[0] == "0" or secondary not in ("1", "5"):
                continue
            corrected = primary != compact(top.text) or secondary != text[0]
            score = min(top.score, bottom.score, unit.score)
            raw = f"{top.text} / {bottom.text}"
            found.append(Extraction(f"{primary}/{secondary}A", score, raw, corrected, union(top, bottom, unit)))
    return found


def _left_between(unit: Line, top: Line, bottom: Line) -> bool:
    return unit.box[2] <= top.box[0] + top.height and top.center_y <= unit.center_y <= bottom.center_y


# --- serial number ------------------------------------------------------------------------------------


def extract_serial(lines: list[Line]) -> Extraction | None:
    found = []
    for line in lines:
        text = line.text.upper()
        for anchor in SERIAL_ANCHOR.finditer(text):
            rest = text[anchor.end():]
            if value := _serial_value(rest, line):
                found.append(value)
                break
        else:
            if SERIAL_ANCHOR.fullmatch(text.strip()) and (after := _value_to_the_right(line, lines)):
                found.append(after)
    if not found:  # the anchor may be misread; a value shaped like 12/345678 is still a serial number
        found = [
            Extraction(f"{m.group(1)}/{m.group(2)}", line.score, line.text, False, line.box)
            for line in lines
            if (m := SERIAL_ALONE.match(compact(line.text)))
        ]
    return max(found, key=lambda x: x.score, default=None)


def _serial_value(text: str, line: Line) -> Extraction | None:
    match = SERIAL_VALUE.match(text.strip())
    if not match:
        return None
    head, separator, tail = match.groups()
    head_digits, tail_digits = _digits(head), _digits(tail)
    if not head_digits or not tail_digits:
        return None
    value = f"{head_digits}{separator}{tail_digits}"
    corrected = value != f"{head}{separator}{tail}"
    return Extraction(value, line.score, line.text, corrected, line.box)


def _value_to_the_right(anchor: Line, lines: list[Line]) -> Extraction | None:
    """ "Nr." alone, its value on the same row to the right. """
    for line in sorted(lines, key=lambda x: x.box[0]):
        same_row = abs(line.center_y - anchor.center_y) < max(line.height, anchor.height) * 0.6
        if line is not anchor and same_row and line.box[0] >= anchor.box[2] - anchor.height:
            if found := _serial_value(line.text.upper(), line):
                raw = f"{anchor.text} {line.text}"
                score = min(found.score, anchor.score)
                return Extraction(found.value, score, raw, found.corrected, union(anchor, line))
    return None


# --- yellow label -------------------------------------------------------------------------------------


def extract_designation(lines: list[Line]) -> Extraction | None:
    """One designation line, or two when the second stands right under the first."""
    candidates = [line for line in lines if DESIGNATION.match(_clean(line.text))]
    found = []
    for top in candidates:
        if any(_under(top, other) for other in candidates):
            continue  # not the first line of a label
        below = next((other for other in candidates if _under(other, top)), None)
        parts = [top] + ([below] if below else [])
        value = " / ".join(_clean(part.text) for part in parts)
        raw = " / ".join(p.text for p in parts)
        found.append(Extraction(value, min(p.score for p in parts), raw, False, union(*parts)))
    # the label with the most lines, then the biggest print, then the most confident
    return max(found, key=lambda x: (x.value.count("/"), x.box[3] - x.box[1], x.score), default=None)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.upper().strip())


def _under(lower: Line, upper: Line) -> bool:
    """The lower line is the second line of the label that starts with the upper one."""
    gap = lower.box[1] - upper.box[3]
    return lower is not upper and -upper.height / 2 <= gap <= upper.height and overlaps_horizontally(upper, lower)


# --- per type -----------------------------------------------------------------------------------------


def extract_current_transformer(lines: list[Line]) -> dict[str, Extraction | None]:
    return {
        "ratio": extract_ratio(lines),
        "serial_no": extract_serial(lines),
        "yellow_label": extract_designation(lines),
    }


def extract_voltage_transformer(lines: list[Line]) -> dict[str, Extraction | None]:
    return {"serial_no": extract_serial(lines), "yellow_label": extract_designation(lines)}


def fit_answer(name: str, text: str) -> str | None:
    """The LLM's answer fitted with the same rules: "Ratio 5000/1 A" -> "5000/1A", "S.N 12345678" -> "12345678"."""
    text = text.strip()
    if not text:
        return None
    line = Line(text, 1.0, (0, 0, 100, 10))
    if name == "ratio":
        found = _ratio_inline(line)
    elif name == "serial_no":
        found = _serial_value(text.upper(), line) or extract_serial([line])
    elif name == "yellow_label":
        pieces = [part.strip() for part in text.split("/") if part.strip()]
        parts = [Line(piece, 1.0, (0, 20 * row, 100, 20 * row + 10)) for row, piece in enumerate(pieces)]
        found = extract_designation(parts)
    else:
        return None
    return found.value if found else None
