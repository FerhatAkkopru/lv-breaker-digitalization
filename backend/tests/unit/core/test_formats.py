"""Format rules. All values here are made up; none of them belong to a real device or order."""

import pytest

from app.core.domain import formats
from app.core.domain.device_types import CIRCUIT_BREAKER, DEVICE_TYPES, DeviceType


def test_template_digit_letter_and_literal():
    assert formats.matches_template("A1-B2", "LD-LD")
    assert not formats.matches_template("A1B2", "LD-LD")
    assert not formats.matches_template("a1-b2", "LD-LD")


def test_template_must_match_whole_value():
    assert not formats.matches_template("A1-B2X", "LD-LD")
    assert not formats.matches_template("XA1-B2", "LD-LD")


@pytest.mark.parametrize("value", ["1234567890"])
def test_valid_order_number(value):
    assert formats.is_valid_order_number(value)


@pytest.mark.parametrize("value", ["123456789", "12345678901", "12345A7890", ""])
def test_invalid_order_number(value):
    assert not formats.is_valid_order_number(value)


def test_valid_id_number():
    assert formats.is_valid_id_number("OE/123456789012")


@pytest.mark.parametrize("value", ["OE/12345678901", "0E/123456789012", "OE123456789012", "OE/12345678901X"])
def test_invalid_id_number(value):
    assert not formats.is_valid_id_number(value)


def test_valid_mlfb():
    assert formats.is_valid_mlfb("3WA1234-5AB67-8CD9")


@pytest.mark.parametrize("value", ["3WA1234-5AB67-8CD", "3VA1234-5AB67-8CD9", "3WA1234-5AB67-8CD9 Z=A12"])
def test_invalid_mlfb(value):
    assert not formats.is_valid_mlfb(value)


@pytest.mark.parametrize("value", ["A12", "A12 B34 C56"])
def test_valid_mlfb_options(value):
    assert formats.is_valid_mlfb_options(value)


@pytest.mark.parametrize("value", ["", "Z=A12", "A12  B34", "A1", "a12"])
def test_invalid_mlfb_options(value):
    assert not formats.is_valid_mlfb_options(value)


@pytest.mark.parametrize("value", ["630A", "1000A", "6300A"])
def test_valid_in_rating(value):
    assert formats.is_valid_in_rating(value)


@pytest.mark.parametrize("value", ["1000", "1000 A", "0630A", "63A", "10000A"])
def test_invalid_in_rating(value):
    assert not formats.is_valid_in_rating(value)


@pytest.mark.parametrize("value", ["-QA1 / -AB01", "-QA12 / -ABCD99"])
def test_valid_yellow_label(value):
    assert formats.is_valid_yellow_label(value)


@pytest.mark.parametrize("value", ["QA1 / AB01", "-QA1/-AB01", "-QA1 / -A01", "-QB1 / -AB01"])
def test_invalid_yellow_label(value):
    assert not formats.is_valid_yellow_label(value)


def test_circuit_breaker_fields():
    assert CIRCUIT_BREAKER.field_names == ("mlfb", "mlfb_options", "id_no", "in_rating", "yellow_label")
    assert not CIRCUIT_BREAKER.field("mlfb_options").required
    assert CIRCUIT_BREAKER.field("id_no").validate("OE/123456789012")


def test_unknown_field_raises():
    with pytest.raises(KeyError):
        CIRCUIT_BREAKER.field("serial_no")


def test_every_device_type_has_a_spec():
    assert set(DEVICE_TYPES) == set(DeviceType)



@pytest.mark.parametrize("value, valid", [("1000/5A", True), ("2000/1A", True), ("1000/2A", False), ("0100/5A", False)])
def test_a_current_transformer_ratio_has_a_1_or_5_ampere_secondary(value, valid):
    assert formats.is_valid_ct_ratio(value) is valid


@pytest.mark.parametrize(
    "value, valid", [("12345678", True), ("12/345678", True), ("2026-123456", True), ("12-34", False), ("AB123456", False)]
)
def test_serial_numbers_as_the_makers_print_them(value, valid):
    assert formats.is_valid_serial_number(value) is valid


@pytest.mark.parametrize(
    "value, valid", [("-NA", True), ("-AB 1 2 / -12345", True), ("-TB12", True), ("TB12", False), ("-TB12 / ", False)]
)
def test_a_transformer_yellow_label_is_one_or_two_designations(value, valid):
    assert formats.is_valid_designation_label(value) is valid
