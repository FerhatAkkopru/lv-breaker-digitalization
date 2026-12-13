"""Field extraction rules, moved with their tests from experiments/evaluation.

All values here are synthetic: no real order, ID or serial numbers are used.
"""

import pytest

from app.adapters.outbound.ocr.breaker_fields import (
    Line,
    extract_all,
    extract_id,
    extract_in_rating,
    extract_mlfb,
    extract_mlfb_options,
    extract_yellow_label,
    fit_answer,
    fit_template,
)


def line(text: str, box: tuple[int, int, int, int] = (0, 0, 100, 20), score: float = 0.99) -> Line:
    return Line(text=text, score=score, box=box)


# --- fit_template ---------------------------------------------------------------

def test_fit_template_fixes_digit_and_letter_positions():
    assert fit_template("1O5", "DDD") == "105"
    assert fit_template("A8C", "LLL") == "ABC"


def test_fit_template_rejects_wrong_length():
    assert fit_template("12", "DDD") is None


# --- 3WA product code (MLFB) -------------------------------------------------------

def test_mlfb_read_exactly():
    result = extract_mlfb([line("3WA1234-5AB67-8CD9")])
    assert result.value == "3WA1234-5AB67-8CD9"
    assert result.corrected is False


def test_mlfb_fixes_confused_characters():
    result = extract_mlfb([line("3WAI234-SAB67-BCDQ")])
    assert result.value == "3WA1234-5AB67-8CD0"
    assert result.corrected is True


def test_mlfb_rejects_truncated_code():
    assert extract_mlfb([line("3WA1234-5AB67-8C")]) is None


# --- ID number ---------------------------------------------------------------------

def test_id_inside_longer_line():
    result = extract_id([line("ID-No.: OE/123456789012")])
    assert result.value == "OE/123456789012"
    assert result.corrected is False


def test_id_with_slash_read_as_one_and_o_read_as_zero():
    result = extract_id([line("0E1123456789012")])
    assert result.value == "OE/123456789012"
    assert result.corrected is True


def test_id_without_slash():
    assert extract_id([line("OE123456789012")]).value == "OE/123456789012"


def test_id_rejects_truncated_number():
    assert extract_id([line("OE12345678")]) is None


# --- Rated current (In) ------------------------------------------------------------

def test_in_on_one_line():
    assert extract_in_rating([line("In max 1000 A")]).value == "1000A"


def test_in_anchor_and_value_in_separate_boxes():
    lines = [line("Inmax", box=(0, 0, 50, 20)), line("1000A", box=(55, 0, 100, 20))]
    assert extract_in_rating(lines).value == "1000A"


def test_in_ignores_value_on_another_row():
    lines = [line("In", box=(0, 0, 20, 20)), line("1000A", box=(30, 100, 80, 120))]
    assert extract_in_rating(lines) is None


def test_in_ignores_voltage():
    assert extract_in_rating([line("1000V")]) is None


# --- Yellow label ------------------------------------------------------------------

def test_yellow_label_two_lines():
    lines = [line("-QA1", box=(10, 0, 50, 20)), line("-ABC01", box=(5, 20, 60, 40))]
    result = extract_yellow_label(lines)
    assert result.value == "-QA1 / -ABC01"
    assert result.corrected is False


def test_yellow_label_adds_missing_dashes_and_marks_corrected():
    lines = [line("QA1", box=(10, 0, 50, 20)), line("ABC01", box=(5, 20, 60, 40))]
    result = extract_yellow_label(lines)
    assert result.value == "-QA1 / -ABC01"
    assert result.corrected is True


def test_yellow_label_uses_vertical_order_not_list_order():
    lines = [line("ABC01", box=(5, 20, 60, 40)), line("QA1", box=(10, 0, 50, 20))]
    assert extract_yellow_label(lines).value == "-QA1 / -ABC01"


def test_yellow_label_ignores_codes_far_away():
    lines = [line("QA1", box=(10, 0, 50, 20)), line("ABC01", box=(500, 20, 560, 40))]
    assert extract_yellow_label(lines) is None


# --- MLFB options (Z=...) ----------------------------------------------------------

def test_options_on_one_line():
    result = extract_mlfb_options([line("Z=A12 B34 C56")])
    assert result.value == "A12 B34 C56"
    assert result.corrected is False


def test_options_split_into_boxes_and_fixed():
    lines = [
        line("Z-A12", box=(0, 0, 50, 20)),
        line("B3O", box=(55, 0, 85, 20)),
        line("C56", box=(90, 0, 120, 20)),
    ]
    result = extract_mlfb_options(lines)
    assert result.value == "A12 B30 C56"
    assert result.corrected is True


# --- boxes for cropping ------------------------------------------------------------

def test_single_line_value_keeps_its_box():
    result = extract_id([line("ID-No.: OE/123456789012", box=(10, 20, 300, 50))])
    assert result.box == (10, 20, 300, 50)


def test_value_from_two_lines_covers_both_boxes():
    result = extract_yellow_label([line("-QA1", box=(100, 100, 160, 130)), line("-ABC01", box=(90, 135, 190, 165))])
    assert result.box == (90, 100, 190, 165)


def test_extract_all_returns_every_field_even_when_missing():
    results = extract_all([line("OE/123456789012")])
    assert set(results) == {"mlfb", "mlfb_options", "id_no", "in_rating", "yellow_label"}
    assert results["id_no"].value == "OE/123456789012"
    assert results["mlfb"] is None


@pytest.mark.parametrize(
    ("name", "answer", "fitted"),
    [
        ("mlfb", "3WA1110-3AE02-1AAO", "3WA1110-3AE02-1AA0"),
        ("id_no", "0E123456789012", "OE/123456789012"),
        ("in_rating", "1O00 A", "1000A"),
        ("mlfb_options", "D8O F40", "D80 F40"),
        ("yellow_label", "-QA1 / ABC01", "-QA1 / -ABC01"),
        ("id_no", "no id here", None),
    ],
)
def test_a_plain_answer_is_fitted_with_the_ocr_character_fixes(name, answer, fitted):
    assert fit_answer(name, answer) == fitted
