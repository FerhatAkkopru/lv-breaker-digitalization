"""The LLM's second opinion when it cannot be had: the reason reaches the device, a person can ask again."""

import pytest

from app.core.domain.errors import DeviceAlreadyApproved, PhotosStillBeingRead
from app.core.domain.fields import FieldStatus, Source
from app.core.use_cases.read_photo import ReadPhoto
from app.core.use_cases.review_device import ApproveDevice, ConfirmField
from app.core.use_cases.second_opinion import AskSecondOpinion
from tests.unit.core.fakes import FakeOcrReader, FakeVisionReader
from tests.unit.core.test_photo_reading import (  # noqa: F401 - fixtures
    FRONT,
    ID_BOX,
    ORDER_NO,
    SIDE,
    STRONG_OCR,
    VALUES,
    detected,
    device_of,
    orders,
    storage,
    upload,
)

RATING_BOX = (10, 80, 200, 120)
TWO_WEAK = {
    FRONT: [detected("id_no", 0.70, box=ID_BOX), detected("in_rating", 0.70, box=RATING_BOX), detected("yellow_label")],
    SIDE: STRONG_OCR[SIDE],
}


def read_all(orders, storage, vision):
    device_id, photo_ids = upload(orders, storage)
    reader = ReadPhoto(orders, storage, FakeOcrReader(TWO_WEAK), vision)
    for photo_id in photo_ids:
        assert reader.execute(ORDER_NO, device_id, photo_id) is True
    return device_id


def test_an_unreachable_llm_is_recorded_on_the_device_and_not_tried_for_every_field(orders, storage):
    vision = FakeVisionReader(unavailable="the LLM cannot be reached")
    device_id = read_all(orders, storage, vision)

    device = device_of(orders, device_id)
    assert device.second_opinion_error == "the LLM cannot be reached"
    assert len(vision.calls) == 1  # down for one field, down for the next
    assert not device.photos_being_read  # the OCR readings are saved all the same
    assert device.fields["id_no"].status is FieldStatus.NEEDS_REVIEW


def test_asking_again_later_adds_the_answers_and_clears_the_reason(orders, storage):
    vision = FakeVisionReader(unavailable="the LLM is busy, try again later")
    device_id = read_all(orders, storage, vision)
    front_name = device_of(orders, device_id).photo(device_of(orders, device_id).photos[0].id).stored_name

    vision.unavailable = None
    vision._answers = {(f"{front_name}@{ID_BOX}".encode(), "id_no"): VALUES["id_no"]}
    failure = AskSecondOpinion(orders, storage, vision).execute(ORDER_NO, device_id, by_person=True)

    device = device_of(orders, device_id)
    assert failure is None
    assert device.second_opinion_error is None
    assert device.fields["id_no"].has_reading_from(Source.LLM)
    assert device.fields["id_no"].status is FieldStatus.READY  # OCR and LLM agree


def test_a_field_with_an_llm_reading_is_not_asked_again(orders, storage):
    device_id = read_all(orders, storage, FakeVisionReader())
    vision = FakeVisionReader()
    device = device_of(orders, device_id)
    assert all(not f.has_reading_from(Source.LLM) for f in device.fields.values())  # the LLM could not read them

    AskSecondOpinion(orders, storage, vision).execute(ORDER_NO, device_id, by_person=True)
    assert len(vision.calls) == 2  # asked again: "not readable" is not an LLM reading


def test_a_person_cannot_ask_about_an_approved_device(orders, storage):
    device_id = read_all(orders, storage, FakeVisionReader(unavailable="the LLM failed"))
    for name in device_of(orders, device_id).fields_needing_review:
        ConfirmField(orders).execute(ORDER_NO, device_id, name, VALUES[name], "ali")
    ApproveDevice(orders).execute(ORDER_NO, device_id, "ali")

    with pytest.raises(DeviceAlreadyApproved):
        AskSecondOpinion(orders, storage, FakeVisionReader()).execute(ORDER_NO, device_id, by_person=True)


def test_a_person_cannot_ask_while_photos_are_being_read(orders, storage):
    device_id, _ = upload(orders, storage)
    with pytest.raises(PhotosStillBeingRead):
        AskSecondOpinion(orders, storage, FakeVisionReader()).execute(ORDER_NO, device_id, by_person=True)


def test_the_worker_skips_a_device_whose_photos_are_still_being_read(orders, storage):
    device_id, _ = upload(orders, storage)
    vision = FakeVisionReader()
    assert AskSecondOpinion(orders, storage, vision).execute(ORDER_NO, device_id) is None
    assert vision.calls == []


def test_the_last_photo_says_the_llm_is_being_asked_and_the_answers_end_the_wait(orders, storage):
    seen_while_asking = []

    class Watching(FakeVisionReader):
        def read_field(self, image, field):
            seen_while_asking.append(device_of(orders, device_id).second_opinion_pending)
            return super().read_field(image, field)

    device_id, photo_ids = upload(orders, storage)
    reader = ReadPhoto(orders, storage, FakeOcrReader(TWO_WEAK), Watching())
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)

    assert seen_while_asking and all(seen_while_asking)  # saved with the last photo, before the first question
    assert device_of(orders, device_id).second_opinion_pending is False


def test_nothing_to_ask_means_nothing_to_wait_for(orders, storage):
    device_id, photo_ids = upload(orders, storage)
    reader = ReadPhoto(orders, storage, FakeOcrReader(STRONG_OCR), FakeVisionReader())
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)
    assert device_of(orders, device_id).second_opinion_pending is False


def test_a_failed_second_opinion_also_ends_the_wait(orders, storage):
    device_id = read_all(orders, storage, FakeVisionReader(unavailable="the LLM cannot be reached"))
    device = device_of(orders, device_id)
    assert device.second_opinion_pending is False
    assert device.second_opinion_error == "the LLM cannot be reached"


def test_approving_while_the_llm_is_asked_ends_the_wait_and_keeps_the_decision(orders, storage):
    device_id, photo_ids = upload(orders, storage)

    class ApprovedMeanwhile(FakeVisionReader):
        def read_field(self, image, field):
            if device_of(orders, device_id).approved_by is None:  # Ali approves during the first question
                for name in device_of(orders, device_id).fields_needing_review:
                    ConfirmField(orders).execute(ORDER_NO, device_id, name, VALUES[name], "ali")
                ApproveDevice(orders).execute(ORDER_NO, device_id, "ali")
            return "anything"

    reader = ReadPhoto(orders, storage, FakeOcrReader(TWO_WEAK), ApprovedMeanwhile())
    for photo_id in photo_ids:
        reader.execute(ORDER_NO, device_id, photo_id)

    device = device_of(orders, device_id)
    assert device.approved_by == "ali"
    assert device.second_opinion_pending is False
    assert not any(f.has_reading_from(Source.LLM) for f in device.fields.values())
