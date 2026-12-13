"""What the API accepts and returns.

The domain classes are never sent or received directly:
- the API contract stays stable when the domain changes,
- the screen gets exactly what it shows, nothing internal,
- requests accept only the fields listed here (extra="forbid"), so a client cannot slip in
  something like "status": "approved" (mass assignment).
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.domain.consistency import device_warnings
from app.core.domain.device_types import DEVICE_TYPES, DeviceType
from app.core.domain.entities import Device, Order, Panel
from app.core.domain.fields import Field as DomainField
from app.core.domain.fields import Reading
from app.core.domain.history import Action, HistoryEntry
from app.core.ports.order_repository import DeviceMatch, OrderSummary
from app.core.use_cases.read_panel_label import LabelValue, PanelLabel


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- requests ------------------------------------------------------------------


class CreateOrderRequest(Request):
    order_no: str = Field(min_length=1, max_length=20)  # the exact format is checked by the domain
    customer: str = Field(default="", max_length=200)
    cubicle_type: str = Field(default="", max_length=100)
    from_label_photo: bool = False  # the order number is the one read from a panel label photo (for the history)
    first_panel: int | None = Field(default=None, ge=1, le=9999)  # added with the order, e.g. from the same label
    first_panel_from_label_photo: bool = False


class EditOrderRequest(Request):
    customer: str = Field(max_length=200)
    cubicle_type: str = Field(max_length=100)


class AddPanelRequest(Request):
    number: int = Field(ge=1, le=9999)
    from_label_photo: bool = False  # the number is the one read from a panel label photo (for the history)


class AddDeviceRequest(Request):
    device_type: DeviceType


class ConfirmFieldRequest(Request):
    value: str | None = Field(default=None, max_length=200)  # None or empty: confirm an optional field as empty
    accept_invalid_format: bool = False


# --- responses -----------------------------------------------------------------


class LabelValueResponse(BaseModel):
    value: str
    confidence: float
    corrected: bool
    reliable: bool  # false: show it marked, a person checks it before saving


class PanelLabelResponse(BaseModel):
    """What a panel's label says; null where nothing fitting was read. Nothing is stored."""

    order_no: LabelValueResponse | None
    panel_number: LabelValueResponse | None

    @classmethod
    def of(cls, label: PanelLabel) -> "PanelLabelResponse":
        def value(found: LabelValue | None) -> LabelValueResponse | None:
            if found is None:
                return None
            return LabelValueResponse(
                value=found.value, confidence=found.confidence, corrected=found.corrected, reliable=found.reliable
            )

        return cls(order_no=value(label.order_no), panel_number=value(label.panel_number))


class MeResponse(BaseModel):
    name: str  # as written in the user list, whatever case was typed at sign-in


class OrderSummaryResponse(BaseModel):
    order_no: str
    customer: str
    cubicle_type: str
    panel_count: int
    device_count: int
    approved_device_count: int
    last_changed_by: str | None
    last_changed_at: datetime | None


class ReadingResponse(BaseModel):
    value: str
    source: Literal["ocr", "llm"]
    confidence: float | None
    corrected: bool
    photo_id: UUID | None
    box: tuple[int, int, int, int] | None
    crop_url: str | None  # the region the value was read from, ready to show next to the photo


class FieldResponse(BaseModel):
    name: str
    label: str
    required: bool
    identity: bool  # tells one device apart from another, e.g. the ID number
    value: str | None
    status: Literal["ready", "needs_review", "confirmed"]
    valid_format: bool
    has_conflict: bool
    confirmed_by: str | None
    format_override: bool
    readings: list[ReadingResponse]


class PhotoResponse(BaseModel):
    id: UUID
    url: str
    status: Literal["pending", "read", "failed"]  # pending: waiting for the reading worker
    error: str | None  # why the reader gave up, when status is "failed"


class DeviceWarningResponse(BaseModel):
    code: Literal["mixed_photos"]
    message: str


class DeviceResponse(BaseModel):
    id: UUID
    device_type: DeviceType
    status: Literal["draft", "approved"]
    approved_by: str | None
    second_opinion_error: str | None  # why the LLM's second opinion could not be had; the person can ask again
    second_opinion_pending: bool  # the LLM is being asked right now; its answers are on the way
    fields_needing_review: list[str]
    photos: list[PhotoResponse]
    fields: list[FieldResponse]
    warnings: list[DeviceWarningResponse]  # e.g. photos of more than one breaker; they do not block approval



class PanelResponse(BaseModel):
    number: int
    no_devices: bool
    is_complete: bool
    devices: list[DeviceResponse]


class OrderResponse(BaseModel):
    order_no: str
    customer: str
    cubicle_type: str
    version: int
    last_changed_by: str | None
    last_changed_at: datetime | None
    is_ready_for_report: bool
    incomplete_panels: list[int]
    panels: list[PanelResponse]


class CreatedDeviceResponse(BaseModel):
    id: UUID  # the new device, to upload its photos next
    order: OrderResponse


class DeviceValueResponse(BaseModel):
    name: str
    label: str  # as on the screen, e.g. "Serial number"
    value: str


class DeviceMatchResponse(BaseModel):
    order_no: str
    customer: str
    panel_number: int
    device_number: int
    device_id: UUID
    device_type: DeviceType
    approved: bool
    field: str | None  # the searchable field the text was found in, e.g. id_no; null when no text was given
    value: str | None
    values: list[DeviceValueResponse]  # the device's current values, in the order of its type's fields


def device_match_response(match: DeviceMatch) -> DeviceMatchResponse:
    specs = DEVICE_TYPES[DeviceType(match.device_type)].fields
    values = [
        DeviceValueResponse(name=spec.name, label=spec.label, value=match.values[spec.name])
        for spec in specs
        if spec.name in match.values
    ]
    return DeviceMatchResponse(**{**match.__dict__, "values": values})


class HistoryEntryResponse(BaseModel):
    at: datetime
    user: str
    action: Action
    panel_number: int | None
    device_id: UUID | None
    detail: str | None


def history_entry_response(entry: HistoryEntry) -> HistoryEntryResponse:
    return HistoryEntryResponse(
        at=entry.at, user=entry.user, action=entry.action, panel_number=entry.panel_number,
        device_id=entry.device_id, detail=entry.detail,
    )


class ErrorResponse(BaseModel):
    error: str  # a stable code the screen can react to, e.g. "concurrent_modification"
    message: str  # a sentence a person can read
    details: dict | None = None  # e.g. who changed the order in between


# --- domain -> response ----------------------------------------------------------


def photo_url(stored_name: str) -> str:
    return f"/api/photos/{stored_name}"


def crop_url(stored_name: str, box: tuple[int, int, int, int], turn: int = 0) -> str:
    x1, y1, x2, y2 = box
    return f"/api/photos/{stored_name}/crop?x1={x1}&y1={y1}&x2={x2}&y2={y2}" + (f"&turn={turn}" if turn else "")


def summary_response(summary: OrderSummary) -> OrderSummaryResponse:
    return OrderSummaryResponse(**vars(summary))


def order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        order_no=order.order_no,
        customer=order.customer,
        cubicle_type=order.cubicle_type,
        version=order.version,
        last_changed_by=order.last_changed_by,
        last_changed_at=order.last_changed_at,
        is_ready_for_report=order.is_ready_for_report,
        incomplete_panels=order.incomplete_panels,
        panels=[_panel_response(panel) for panel in sorted(order.panels.values(), key=lambda p: p.number)],
    )


def _panel_response(panel: Panel) -> PanelResponse:
    return PanelResponse(
        number=panel.number,
        no_devices=panel.no_devices,
        is_complete=panel.is_complete,
        devices=[device_response(device) for device in panel.devices],
    )


def device_response(device: Device) -> DeviceResponse:
    stored_names = {photo.id: photo.stored_name for photo in device.photos}
    return DeviceResponse(
        id=device.id,
        device_type=device.device_type,
        status=device.status.value,
        approved_by=device.approved_by,
        second_opinion_error=device.second_opinion_error,
        warnings=[DeviceWarningResponse(code=w.code, message=w.message) for w in device_warnings(device)],
        second_opinion_pending=device.second_opinion_pending,
        fields_needing_review=device.fields_needing_review,
        photos=[
            PhotoResponse(id=photo.id, url=photo_url(photo.stored_name), status=photo.status.value, error=photo.error)
            for photo in device.photos
        ],
        fields=[_field_response(field, stored_names) for field in device.fields.values()],
    )


def _field_response(field: DomainField, stored_names: dict[UUID, str]) -> FieldResponse:
    return FieldResponse(
        name=field.name,
        label=field.spec.label,
        required=field.spec.required,
        identity=field.spec.identity,
        value=field.value,
        status=field.status.value,
        valid_format=field.value is not None and field.spec.validate(field.value),
        has_conflict=field.has_conflict,
        confirmed_by=field.confirmed_by,
        format_override=field.format_override,
        readings=[_reading_response(reading, stored_names) for reading in field.readings],
    )


def _reading_response(reading: Reading, stored_names: dict[UUID, str]) -> ReadingResponse:
    stored_name = stored_names.get(reading.photo_id) if reading.photo_id else None
    return ReadingResponse(
        value=reading.value,
        source=reading.source.value,
        confidence=reading.confidence,
        corrected=reading.corrected,
        photo_id=reading.photo_id,
        box=reading.box,
        crop_url=crop_url(stored_name, reading.box, reading.turn) if stored_name and reading.box else None,
    )
