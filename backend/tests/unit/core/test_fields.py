"""Field status rules. All values are made up."""

from uuid import uuid4

import pytest

from app.core.domain.device_types import CIRCUIT_BREAKER
from app.core.domain.errors import FieldNotConfirmed, InvalidFieldValue, MissingRequiredValue
from app.core.domain.fields import Field, FieldStatus, Reading, Source

VALID_ID = "OE/123456789012"
OTHER_VALID_ID = "OE/210987654321"
INVALID_ID = "OE/1234567"

PHOTO_A = uuid4()
PHOTO_B = uuid4()


def id_field() -> Field:
    return Field(CIRCUIT_BREAKER.field("id_no"))


def ocr(value, confidence=0.99, photo=PHOTO_A, corrected=False) -> Reading:
    return Reading(value, Source.OCR, photo, confidence, corrected)


def llm(value, photo=PHOTO_A) -> Reading:
    return Reading(value, Source.LLM, photo)


def test_new_field_needs_review_and_has_no_value():
    field = id_field()
    assert field.status is FieldStatus.NEEDS_REVIEW
    assert field.value is None


def test_one_strong_ocr_reading_is_ready():
    field = id_field()
    field.add_reading(ocr(VALID_ID))
    assert field.status is FieldStatus.READY
    assert field.value == VALID_ID


def test_low_confidence_needs_review_but_keeps_the_value_as_a_suggestion():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.90))
    assert field.status is FieldStatus.NEEDS_REVIEW
    assert field.value == VALID_ID


def test_corrected_reading_needs_a_second_opinion():
    field = id_field()
    field.add_reading(ocr(VALID_ID, corrected=True))
    assert field.status is FieldStatus.NEEDS_REVIEW


def test_llm_reading_alone_is_never_enough():
    field = id_field()
    field.add_reading(llm(VALID_ID))
    assert field.status is FieldStatus.NEEDS_REVIEW


def test_llm_agreeing_with_weak_ocr_makes_it_ready():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.80))
    field.add_reading(llm(VALID_ID))
    assert field.status is FieldStatus.READY


def test_llm_disagreeing_with_ocr_needs_review():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.80))
    field.add_reading(llm(OTHER_VALID_ID))
    assert field.status is FieldStatus.NEEDS_REVIEW
    assert field.has_conflict
    assert field.value == VALID_ID  # the reading with a confidence wins as suggestion


def test_two_weak_ocr_readings_agreeing_are_not_enough():
    # same engine, same blind spots: agreement between two photos is not independent evidence
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_A))
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_B))
    assert field.status is FieldStatus.NEEDS_REVIEW


def test_weak_ocr_readings_from_two_photos_become_ready_when_llm_agrees():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_A))
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_B))
    field.add_reading(llm(VALID_ID, photo=PHOTO_A))
    assert field.status is FieldStatus.READY


def test_two_photos_with_different_ids_need_review():
    field = id_field()
    field.add_reading(ocr(VALID_ID, photo=PHOTO_A))
    field.add_reading(ocr(OTHER_VALID_ID, photo=PHOTO_B))
    assert field.status is FieldStatus.NEEDS_REVIEW
    assert field.has_conflict


def test_invalid_reading_from_a_blurred_photo_does_not_block_a_valid_one():
    field = id_field()
    field.add_reading(ocr(INVALID_ID, photo=PHOTO_A))
    field.add_reading(ocr(VALID_ID, photo=PHOTO_B))
    assert field.status is FieldStatus.READY
    assert field.value == VALID_ID


def test_only_invalid_readings_need_review_with_the_best_one_as_suggestion():
    field = id_field()
    field.add_reading(ocr(INVALID_ID, confidence=0.99))
    assert field.status is FieldStatus.NEEDS_REVIEW
    assert field.value == INVALID_ID


def test_threshold_is_configurable():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.92), threshold=0.90)
    assert field.status is FieldStatus.READY


def test_confirm_valid_value():
    field = id_field()
    field.confirm(VALID_ID, user="tester")
    assert field.status is FieldStatus.CONFIRMED
    assert field.confirmed_by == "tester"
    assert not field.format_override


def test_confirm_invalid_value_is_refused_by_default():
    field = id_field()
    with pytest.raises(InvalidFieldValue):
        field.confirm(INVALID_ID, user="tester")
    assert field.status is FieldStatus.NEEDS_REVIEW


def test_confirm_invalid_value_when_the_user_accepts_it():
    field = id_field()
    field.confirm(INVALID_ID, user="tester", accept_invalid_format=True)
    assert field.status is FieldStatus.CONFIRMED
    assert field.format_override


def test_required_field_cannot_be_confirmed_empty():
    with pytest.raises(MissingRequiredValue):
        id_field().confirm("  ", user="tester")


def test_optional_field_can_be_confirmed_empty():
    field = Field(CIRCUIT_BREAKER.field("mlfb_options"))
    field.confirm(None, user="tester")
    assert field.status is FieldStatus.CONFIRMED
    assert field.value is None


def test_machine_readings_do_not_override_a_confirmed_value():
    field = id_field()
    field.confirm(VALID_ID, user="tester")
    field.add_reading(ocr(OTHER_VALID_ID))
    assert field.status is FieldStatus.CONFIRMED
    assert field.value == VALID_ID


# --- a removed photo --------------------------------------------------------


def test_removing_a_photo_decides_again_from_the_readings_left():
    field = id_field()
    field.add_reading(ocr(VALID_ID, photo=PHOTO_A))
    field.add_reading(ocr(OTHER_VALID_ID, photo=PHOTO_B))  # a photo of another device
    assert field.status is FieldStatus.NEEDS_REVIEW

    field.drop_readings_from(PHOTO_B)

    assert [r.value for r in field.readings] == [VALID_ID]
    assert (field.value, field.status) == (VALID_ID, FieldStatus.READY)


def test_removing_a_photo_drops_its_llm_reading_too():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_A))
    field.add_reading(llm(VALID_ID, photo=PHOTO_A))
    assert field.status is FieldStatus.READY  # OCR and LLM agree

    field.drop_readings_from(PHOTO_A)

    assert field.readings == []
    assert (field.value, field.status) == (None, FieldStatus.NEEDS_REVIEW)


def test_a_value_chosen_from_the_removed_photo_alone_goes_back_to_a_person_as_a_suggestion():
    # The photo may have been removed because it shows another breaker: the choice rested on it.
    field = id_field()
    field.add_reading(ocr(VALID_ID, photo=PHOTO_A))
    field.confirm(VALID_ID, "ali")

    field.drop_readings_from(PHOTO_A)

    assert field.readings == []
    assert (field.value, field.status, field.confirmed_by) == (VALID_ID, FieldStatus.NEEDS_REVIEW, None)


def test_a_value_chosen_from_the_removed_photo_is_decided_again_from_the_other_photos():
    field = id_field()
    field.add_reading(ocr(OTHER_VALID_ID, photo=PHOTO_A))
    field.add_reading(ocr(VALID_ID, photo=PHOTO_B))
    field.confirm(OTHER_VALID_ID, "ali")

    field.drop_readings_from(PHOTO_A)

    assert (field.value, field.status, field.confirmed_by) == (VALID_ID, FieldStatus.READY, None)


def test_a_confirmed_value_another_photo_also_shows_stays():
    field = id_field()
    field.add_reading(ocr(VALID_ID, photo=PHOTO_A))
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_B))
    field.confirm(VALID_ID, "ali")

    field.drop_readings_from(PHOTO_A)

    assert (field.value, field.status, field.confirmed_by) == (VALID_ID, FieldStatus.CONFIRMED, "ali")


@pytest.mark.parametrize("typed", [VALID_ID, None], ids=["typed value", "not on the label"])
def test_a_value_a_person_typed_stays_when_a_photo_is_removed(typed):
    field = Field(CIRCUIT_BREAKER.field("mlfb_options")) if typed is None else id_field()
    field.add_reading(ocr("D80 F40" if typed is None else OTHER_VALID_ID, photo=PHOTO_A))
    field.confirm(typed, "ali")

    field.drop_readings_from(PHOTO_A)

    assert (field.value, field.status, field.confirmed_by) == (typed, FieldStatus.CONFIRMED, "ali")


# --- a decision taken back ---------------------------------------------------


def test_taking_a_decision_back_lets_the_readings_decide_again():
    field = id_field()
    field.add_reading(ocr(VALID_ID))
    field.confirm(OTHER_VALID_ID, "ali")  # chosen by mistake

    field.undo_confirmation()

    assert (field.value, field.status, field.confirmed_by) == (VALID_ID, FieldStatus.READY, None)


def test_taking_back_a_value_kept_in_an_unexpected_format_clears_that_too():
    field = id_field()
    field.confirm(INVALID_ID, "ali", accept_invalid_format=True)

    field.undo_confirmation()

    assert (field.value, field.status, field.format_override) == (None, FieldStatus.NEEDS_REVIEW, False)


def test_only_a_decision_by_a_person_can_be_taken_back():
    field = id_field()
    field.add_reading(ocr(VALID_ID))

    with pytest.raises(FieldNotConfirmed):
        field.undo_confirmation()


def test_removing_a_photo_without_readings_changes_nothing():
    field = id_field()
    field.add_reading(ocr(VALID_ID, confidence=0.80, photo=PHOTO_A))

    field.drop_readings_from(PHOTO_B)

    assert (len(field.readings), field.status) == (1, FieldStatus.NEEDS_REVIEW)


# --- the suggested value -----------------------------------------------------


def test_a_reading_that_holds_another_whole_is_suggested_first():
    field = Field(CIRCUIT_BREAKER.field("mlfb_options"))
    field.add_reading(Reading("S08", Source.OCR, PHOTO_A, 0.993))  # cut off on one photo
    field.add_reading(Reading("D80 F40 S08", Source.OCR, PHOTO_B, 0.99))

    assert field.value == "D80 F40 S08"
    assert field.status is FieldStatus.NEEDS_REVIEW  # still a disagreement: a person decides
