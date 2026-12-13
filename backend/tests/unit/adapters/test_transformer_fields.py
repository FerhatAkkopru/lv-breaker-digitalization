"""Transformer field rules on OCR lines shaped like those read from real labels. All values are made up."""

import pytest

from app.adapters.outbound.ocr.label_text import Line
from app.adapters.outbound.ocr.transformer_fields import (
    extract_current_transformer,
    extract_designation,
    extract_ratio,
    extract_serial,
    extract_voltage_transformer,
    fit_answer,
)


def line(text: str, box: tuple[int, int, int, int] = (0, 0, 200, 30), score: float = 0.99) -> Line:
    return Line(text, score, box)


# A label printed sideways and read along its lines (the boxes stand upright)
SIDEWAYS_CT = [
    line("-AB 1 2", (500, 270, 620, 300)),
    line("-12345", (517, 296, 600, 331), 1.0),
    line("Ratio 2000/1 A", (536, 440, 582, 651)),
    line("Burden 30 VA Class 0,2", (523, 669, 573, 1012)),
    line(".72/3 kV - freq.= 50-60 Hz", (468, 915, 517, 1227)),
    line("S.N12345678", (520, 1046, 562, 1218)),
]

# A label with the ratio as a fraction next to "A" and the serial number after "Nr."
FRACTION_CT = [
    line("=801_0,72/3KV", (563, 728, 676, 751)),
    line("50-80 Hz-5/50°C E", (538, 761, 678, 778)),
    line("1000", (533, 818, 578, 840)),
    line("A", (479, 834, 495, 854)),
    line("5", (530, 846, 546, 866)),
    line("VA", (479, 868, 506, 890)),
    line("15", (533, 868, 560, 889)),
    line("Nr.", (479, 920, 506, 942)),
    line("12/345678", (532, 917, 635, 946)),
]


def test_a_current_transformer_printed_in_lines_is_read_whole():
    found = extract_current_transformer(SIDEWAYS_CT)

    assert found["ratio"].value == "2000/1A"
    assert found["serial_no"].value == "12345678"
    assert found["yellow_label"].value == "-AB 1 2 / -12345"


def test_a_ratio_printed_as_a_fraction_is_read_with_its_unit():
    found = extract_current_transformer(FRACTION_CT)

    assert found["ratio"].value == "1000/5A"
    assert found["ratio"].box == (479, 818, 578, 866)  # the fraction and its "A"
    assert found["serial_no"].value == "12/345678"
    assert found["yellow_label"] is None  # not on this photo


def test_a_serial_number_is_taken_without_its_anchor_when_the_anchor_is_misread():
    lines = [line("立 N", (517, 810, 545, 855)), line("12/345678", (562, 834, 643, 858))]  # "Nr." misread

    assert extract_serial(lines).value == "12/345678"


def test_a_voltage_transformer_serial_number_follows_seri_no():
    found = extract_voltage_transformer(
        [line("VOLTAGE TRANSFORMER"), line("A1BC2345678901"), line("VA:1600 Seri No:2026-123456"), line("-TB12")]
    )

    assert found["serial_no"].value == "2026-123456"  # not the article number above it
    assert found["yellow_label"].value == "-TB12"


@pytest.mark.parametrize(
    "text, value, corrected",
    [("Ratio 2000/1 A", "2000/1A", False), ("RATIO 2OOO/5A", "2000/5A", True), ("Ratio 2000/3 A", None, False)],
)
def test_ratio_digits_are_fixed_and_only_1_or_5_amperes_are_secondaries(text, value, corrected):
    found = extract_ratio([line(text)])

    if value is None:
        assert found is None
    else:
        assert (found.value, found.corrected) == (value, corrected)


def test_numbers_of_other_kinds_are_not_taken_for_a_ratio():
    assert extract_ratio([line(".72/3 kV"), line("-5/50°C"), line("12/345678")]) is None


def test_wire_markers_and_other_text_are_not_yellow_labels():
    assert extract_designation([line("-TB12.X1:415V"), line("TB12 X1 OV"), line("Op.Temp.-25°C/+130°C")]) is None


@pytest.mark.parametrize(
    "name, answer, fitted",
    [
        ("ratio", "Ratio 2000/1 A", "2000/1A"),
        ("serial_no", "S.N 1234567B", "12345678"),
        ("serial_no", "12/345678", "12/345678"),
        ("yellow_label", "-AB 1 2 / -12345", "-AB 1 2 / -12345"),
        ("ratio", "a lot", None),
    ],
)
def test_an_llm_answer_is_fitted_with_the_same_rules(name, answer, fitted):
    assert fit_answer(name, answer) == fitted
