"""API schemas: what requests accept and how domain objects are turned into responses. Values are made up."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.adapters.inbound.api.schemas import (
    AddPanelRequest,
    ConfirmFieldRequest,
    CreateOrderRequest,
    order_response,
)
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order, Photo
from app.core.domain.fields import Reading, Source

PHOTO = Photo(uuid4(), "a" * 32 + ".jpg")


def order_with_one_device() -> tuple[Order, Device]:
    order = Order("1234567890", customer="Test customer")
    device = Device(DeviceType.CIRCUIT_BREAKER)
    device.add_photo(PHOTO)
    device.add_reading("id_no", Reading("OE/123456789012", Source.OCR, PHOTO.id, 0.80, False, (10, 20, 300, 60)))
    device.add_reading("id_no", Reading("OE/123456789012", Source.LLM, PHOTO.id, box=(10, 20, 300, 60)))
    device.add_reading("in_rating", Reading("1000A", Source.LLM, PHOTO.id))  # read on the whole photo
    order.add_panel(2).add_device(device)
    order.add_panel(1).mark_no_devices()
    return order, device


# --- requests -------------------------------------------------------------


def test_request_refuses_fields_it_does_not_know():
    # a client must not be able to approve or confirm something by adding a field
    with pytest.raises(ValidationError):
        ConfirmFieldRequest.model_validate({"value": "1000A", "status": "confirmed"})


def test_panel_number_must_be_positive():
    with pytest.raises(ValidationError):
        AddPanelRequest(number=0)


def test_long_texts_are_refused():
    with pytest.raises(ValidationError):
        CreateOrderRequest(order_no="1234567890", customer="x" * 201)


# --- responses ------------------------------------------------------------


def test_order_response_lists_panels_by_number_with_their_state():
    order, _ = order_with_one_device()
    response = order_response(order)

    assert [p.number for p in response.panels] == [1, 2]
    assert response.panels[0].no_devices and response.panels[0].is_complete
    assert response.incomplete_panels == [2]
    assert not response.is_ready_for_report


def test_device_response_has_photo_urls_and_every_field():
    order, device = order_with_one_device()
    device_out = order_response(order).panels[1].devices[0]

    assert device_out.photos[0].url == f"/api/photos/{PHOTO.stored_name}"
    assert [f.name for f in device_out.fields] == ["mlfb", "mlfb_options", "id_no", "in_rating", "yellow_label"]
    assert device_out.status == "draft"


def test_field_response_shows_both_readings_with_the_crop_to_display():
    order, _ = order_with_one_device()
    fields = {f.name: f for f in order_response(order).panels[1].devices[0].fields}

    id_no = fields["id_no"]
    assert id_no.status == "ready"  # OCR and LLM agree
    assert [r.source for r in id_no.readings] == ["ocr", "llm"]
    assert id_no.readings[0].crop_url == f"/api/photos/{PHOTO.stored_name}/crop?x1=10&y1=20&x2=300&y2=60"
    assert id_no.valid_format


def test_reading_on_the_whole_photo_has_no_crop():
    order, _ = order_with_one_device()
    fields = {f.name: f for f in order_response(order).panels[1].devices[0].fields}
    assert fields["in_rating"].readings[0].crop_url is None


def test_response_serializes_to_plain_json():
    order, _ = order_with_one_device()
    data = order_response(order).model_dump(mode="json")
    assert data["panels"][1]["devices"][0]["fields"][2]["readings"][0]["box"] == [10, 20, 300, 60]
