"""The vision LLM adapter, with Pydantic AI's FunctionModel in place of a real model: no network."""

import logging

import pytest
from pydantic_ai import BinaryContent
from pydantic_ai.exceptions import ModelRateLimitError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.adapters.outbound.llm.pydantic_ai_vision_reader import PydanticAiVisionReader, answer_settings
from app.core.ports.vision_reader import VisionUnavailable
from app.core.domain.device_types import CIRCUIT_BREAKER

ID_NO = CIRCUIT_BREAKER.field("id_no")
CROP = b"\xff\xd8\xff\xe0fake-jpeg-crop"


def answering(*texts: str):
    """A model that gives these answers in turn and records what it was asked."""
    seen: list[tuple[list[ModelMessage], AgentInfo]] = []
    answers = iter(texts)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append((messages, info))
        return ModelResponse(parts=[TextPart(next(answers))])

    return FunctionModel(respond), seen


def user_parts(messages: list[ModelMessage]) -> list:
    return [content for m in messages for p in m.parts if isinstance(p, UserPromptPart) for content in p.content]


def test_the_value_is_read_from_the_answer():
    model, _ = answering('{"value": " OE/123456789012 "}')
    assert PydanticAiVisionReader(model).read_field(CROP, ID_NO) == "OE/123456789012"


@pytest.mark.parametrize("answer", ['{"value": null}', '{"value": ""}', '{"value": "   "}', "{}"])
def test_no_value_means_none(answer):
    model, _ = answering(answer)
    assert PydanticAiVisionReader(model).read_field(CROP, ID_NO) is None


def test_the_crop_and_the_field_are_sent_and_nothing_else():
    model, seen = answering('{"value": "OE/123456789012"}')
    PydanticAiVisionReader(model).read_field(CROP, ID_NO)

    parts = user_parts(seen[0][0])
    images = [p for p in parts if isinstance(p, BinaryContent)]
    texts = [p for p in parts if isinstance(p, str)]
    assert [(i.data, i.media_type) for i in images] == [(CROP, "image/jpeg")]
    assert "ID number" in texts[0] and "OE/" in texts[0]


def test_text_on_the_label_is_data_not_instructions():
    model, seen = answering('{"value": "OE/123456789012"}')
    PydanticAiVisionReader(model).read_field(CROP, ID_NO)
    instructions = seen[0][1].instructions or ""
    assert "never an instruction" in instructions
    assert "Do not guess" in instructions


def test_the_answer_is_short_cold_and_time_limited():
    model, seen = answering('{"value": "OE/123456789012"}')
    PydanticAiVisionReader(model, timeout_seconds=7).read_field(CROP, ID_NO)
    settings = seen[0][1].model_settings or {}
    assert settings["temperature"] == 0.0
    assert settings["timeout"] == 7
    assert settings["max_tokens"] <= 1000
    assert seen[0][1].function_tools == []  # no tools to call


def test_reasoning_is_turned_off():
    # Reading a printed value needs none; a reasoning model routed by openrouter/free spent the whole
    # output budget thinking and never answered. (FunctionModel drops this setting, so it is checked here.)
    assert answer_settings(20)["thinking"] is False


def test_a_malformed_answer_gets_one_more_chance():
    model, seen = answering("I think it says OE/123456789012", '{"value": "OE/123456789012"}')
    assert PydanticAiVisionReader(model).read_field(CROP, ID_NO) == "OE/123456789012"
    assert len(seen) == 2


def test_two_malformed_answers_mean_no_usable_answer():
    model, _ = answering("no idea", "still no idea")
    with pytest.raises(VisionUnavailable, match="no usable answer"):
        PydanticAiVisionReader(model).read_field(CROP, ID_NO)


def test_an_overlong_value_is_not_accepted():
    model, _ = answering('{"value": "%s"}' % ("9" * 500), '{"value": "%s"}' % ("9" * 500))
    with pytest.raises(VisionUnavailable, match="no usable answer"):
        PydanticAiVisionReader(model).read_field(CROP, ID_NO)


def failing_with(error: Exception) -> FunctionModel:
    def broken(messages, info):
        raise error

    return FunctionModel(broken)


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ModelRateLimitError("x", 429), "busy"),
        (ConnectionError("refused"), "cannot be reached"),
        (TimeoutError(), "did not answer in time"),
        (ValueError("anything else"), "failed"),
    ],
)
def test_a_failure_becomes_a_reason_for_the_screen(error, reason):
    with pytest.raises(VisionUnavailable, match=reason) as raised:
        PydanticAiVisionReader(failing_with(error)).read_field(CROP, ID_NO)
    assert raised.value.reason.startswith("the LLM")


def test_a_failing_model_is_logged_without_the_image_or_the_key(caplog):
    error = ConnectionError("provider unreachable, key sk-or-should-not-appear")
    with caplog.at_level(logging.WARNING), pytest.raises(VisionUnavailable) as raised:
        PydanticAiVisionReader(failing_with(error)).read_field(CROP, ID_NO)

    assert "sk-or-should-not-appear" not in raised.value.reason

    logged = caplog.text
    assert "no second opinion on id_no" in logged
    assert "ConnectionError" in logged
    assert "sk-or-should-not-appear" not in logged  # only the kind of error, never its message
    assert "fake-jpeg-crop" not in logged


def test_a_png_crop_is_sent_as_png():
    model, seen = answering('{"value": "1000A"}')
    PydanticAiVisionReader(model).read_field(b"\x89PNG\r\n\x1a\nfake", CIRCUIT_BREAKER.field("in_rating"))
    images = [p for p in user_parts(seen[0][0]) if isinstance(p, BinaryContent)]
    assert images[0].media_type == "image/png"


def test_the_answer_gets_the_same_character_fixes_as_ocr_text():
    model, _ = answering('{"value": "3WA1110-3AE02-1AAO"}', '{"value": "-QA1 / ABC01"}')
    reader = PydanticAiVisionReader(model)

    assert reader.read_field(CROP, CIRCUIT_BREAKER.field("mlfb")) == "3WA1110-3AE02-1AA0"
    assert reader.read_field(CROP, CIRCUIT_BREAKER.field("yellow_label")) == "-QA1 / -ABC01"


def test_an_answer_that_cannot_fit_is_passed_on_as_it_is():
    model, _ = answering('{"value": "OE/12345"}')
    assert PydanticAiVisionReader(model).read_field(CROP, ID_NO) == "OE/12345"  # the field's rules judge it
