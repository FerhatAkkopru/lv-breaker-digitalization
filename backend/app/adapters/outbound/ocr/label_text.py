"""Text lines read by OCR from a label photo, and the character fixes any label format can use.

Shared by the rules of every device type (circuit_breaker_fields.py, ...): a rule says which positions of a
value must be digits or letters, and fit_template() fixes look-alike characters there (O/0, I/1, S/5, B/8),
so the value can be marked as corrected and checked by a person.
"""

import re
from dataclasses import dataclass

Box = tuple[int, int, int, int]  # x1, y1, x2, y2 in pixels

DIGITS = "0123456789"
# What a character must have been when the format expects a digit / a letter at its position
TO_DIGIT = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "|": "1", "T": "1",
                          "!": "1", "S": "5", "B": "8", "Z": "2", "G": "6", "A": "4"})
TO_LETTER = str.maketrans({"0": "O", "1": "I", "5": "S", "8": "B", "2": "Z", "6": "G", "4": "A"})
DASH_LIKE = "-~_=.'`"


@dataclass(frozen=True)
class Line:
    text: str
    score: float
    box: Box

    @property
    def center_y(self) -> float:
        return (self.box[1] + self.box[3]) / 2

    @property
    def height(self) -> int:
        return max(self.box[3] - self.box[1], 1)


@dataclass(frozen=True)
class Extraction:
    value: str
    score: float      # OCR confidence of the line(s) the value came from (the lowest one)
    raw: str          # the text as the OCR engine read it
    corrected: bool   # True if characters had to be fixed or added to fit the format
    box: Box          # where on the photo the value was read (all lines it came from)


def union(*lines: Line) -> Box:
    return (
        min(line.box[0] for line in lines),
        min(line.box[1] for line in lines),
        max(line.box[2] for line in lines),
        max(line.box[3] for line in lines),
    )


def compact(text: str) -> str:
    """Uppercase and remove all whitespace."""
    return re.sub(r"\s+", "", text.upper())


def fit_template(text: str, template: str) -> str | None:
    """Return text fixed to the template, or None if it cannot fit."""
    if len(text) != len(template):
        return None

    fixed = []
    for char, expected in zip(text, template):
        if expected == "D":
            char = char.translate(TO_DIGIT)
            if char not in DIGITS:
                return None
        elif expected == "L":
            char = char.translate(TO_LETTER)
            if not ("A" <= char <= "Z"):
                return None
        elif char != expected:
            if expected == "-" and char in DASH_LIKE:
                char = expected
            else:
                return None
        fixed.append(char)
    return "".join(fixed)


def same_row(a: Line, b: Line) -> bool:
    return abs(a.center_y - b.center_y) < max(a.height, b.height) * 0.6


def overlaps_horizontally(a: Line, b: Line) -> bool:
    margin = a.height
    return a.box[0] - margin <= b.box[2] and b.box[0] <= a.box[2] + margin
