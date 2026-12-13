"""Order and panel number rules on OCR lines shaped like a SIVACON panel label and a device label (made up)."""

import pytest

from app.adapters.outbound.ocr.label_text import Line
from app.adapters.outbound.ocr.panel_label_fields import (
    extract_order_number,
    extract_panel_label,
    extract_panel_number,
)


def line(text: str, box: tuple[int, int, int, int] = (0, 0, 300, 30), score: float = 0.99) -> Line:
    return Line(text, score, box)


# The panel label as OCR reads it: names and values of a row may come as separate lines
PANEL_LABEL = [
    line("7024012345", (360, 420, 615, 460)),
    line("SIVACON S8", (970, 400, 1180, 440)),
    line("LOT", (368, 560, 432, 595)),
    line(": 1", (638, 550, 682, 585)),
    line("PANO SIRA", (370, 615, 552, 652)),
    line(": 002012", (640, 605, 792, 642)),
    line("TEK H. PANO", (372, 668, 590, 706)),
    line(": 12", (643, 662, 708, 698)),
    line("TEK H. TIPIK", (375, 728, 582, 766)),
    line(": FCB1", (646, 720, 756, 756)),
]


def test_a_panel_label_gives_the_order_number_and_the_panel_number():
    found = extract_panel_label(PANEL_LABEL)

    assert found["order_no"].value == "7024012345"
    assert found["panel_number"].value == "12"  # not PANO SIRA's 002012, not TEK H. TIPIK
    assert found["panel_number"].box == (372, 662, 708, 706)  # the name and its value


@pytest.mark.parametrize("text", ["TEK H. PANO : 12", "TEK H.PANO: 12", "TEKH PANO :12", "TEK H. PAN0 : 12"])
def test_the_panel_number_is_read_whichever_way_the_row_is_split(text):
    assert extract_panel_number([line(text)]).value == "12"


def test_look_alike_characters_in_the_panel_number_are_fixed_and_marked():
    found = extract_panel_number([line("TEK H. PANO : 1O")])

    assert (found.value, found.corrected) == ("10", True)


def test_the_order_number_under_order_number_on_a_device_label_wins_over_other_numbers():
    lines = [
        line("1234567890", (0, 0, 200, 30)),  # some other 10-digit number on the photo
        line("Order Number", (500, 100, 700, 130)),
        line("7O24012345", (500, 135, 700, 165)),  # one O for a 0
        line("DATE : 11.11.2026", (500, 170, 760, 200)),
    ]

    found = extract_order_number(lines)

    assert (found.value, found.corrected) == ("7024012345", True)


def test_numbers_that_are_not_order_numbers_are_left_alone():
    lines = [line("OE/123456789012"), line("ID 12345"), line("TOTALLISTS"), line("0123456789")]

    assert extract_order_number(lines) is None


def test_a_photo_without_a_panel_label_finds_nothing():
    found = extract_panel_label([line("SIEMENS"), line("PUSH TO TRIP")])

    assert found == {"order_no": None, "panel_number": None}


def test_the_panel_number_keeps_its_own_confidence_when_its_name_is_read_less_surely():
    lines = [line("TEK H. PANO", (372, 668, 590, 706), score=0.90), line(": 12", (643, 662, 708, 698), score=0.99)]

    assert extract_panel_number(lines).score == 0.99


def test_a_single_digit_after_a_full_width_colon_is_the_panel_number():
    # as the OCR reads the drawn sample labels: the colon comes back full-width before one digit
    lines = [line("TEK H. PANO", (363, 661, 594, 712), score=0.995), line("：3", (629, 659, 692, 701), score=0.789)]

    found = extract_panel_number(lines)

    assert (found.value, found.score) == ("3", 0.789)
