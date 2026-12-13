"""The HTTP endpoints. Each one checks who is asking, calls one use case and answers.

Every answer about an order carries an ETag with its version. Every change must send that ETag
back as If-Match; a change decided on an older screen is refused with 412 (see dependencies.py).
After a change the whole order is returned, so the screen shows the new state and gets the new ETag.

Handlers are plain functions (not async): reading photos with OCR is CPU work, and FastAPI runs
plain functions in a thread pool so one slow upload does not block other requests.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status

from app.adapters.inbound.api import schemas
from app.adapters.inbound.api.dependencies import CurrentUser, ExpectedVersion, etag
from app.adapters.inbound.api.errors import ApiError
from app.adapters.inbound.api.images import crop_jpeg
from app.adapters.inbound.api.services import Services
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Order
from app.core.domain.errors import InvalidPhoto

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PHOTO_CACHE = "private, max-age=86400, immutable"  # a stored photo never changes; its name is new each time
# A report holds the customer's device data and changes with every decision: kept by no browser or proxy.
REPORT_CACHE = "no-store"


def get_services(request: Request) -> Services:
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]

# Every error answer has the ErrorResponse shape (see errors.py); saying so here puts it into the
# OpenAPI schema, so the screen's generated types know it. 422 is named too, because FastAPI would
# otherwise document its own validation shape, which errors.py replaces.
ERROR_ANSWERS: dict[int | str, dict] = {
    "default": {"model": schemas.ErrorResponse, "description": "Error"},
    422: {"model": schemas.ErrorResponse, "description": "Invalid request or value"},
}

router = APIRouter(prefix="/api", responses=ERROR_ANSWERS)


def _order(response: Response, order: Order) -> schemas.OrderResponse:
    response.headers["ETag"] = etag(order.version)
    return schemas.order_response(order)


def _current(services: Services, response: Response, order_no: str) -> schemas.OrderResponse:
    return _order(response, services.get_order.execute(order_no))


# --- health ---------------------------------------------------------------------


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/me", tags=["system"])
def me(user: CurrentUser) -> schemas.MeResponse:
    """Who the sign-in header belongs to. The screen calls this to check a sign-in."""
    return schemas.MeResponse(name=user)


# --- orders ---------------------------------------------------------------------


@router.get("/orders", tags=["orders"])
def list_orders(services: ServicesDep, user: CurrentUser) -> list[schemas.OrderSummaryResponse]:
    return [schemas.summary_response(summary) for summary in services.list_orders.execute()]


@router.post("/orders", status_code=status.HTTP_201_CREATED, tags=["orders"])
def create_order(
    body: schemas.CreateOrderRequest, services: ServicesDep, user: CurrentUser, response: Response
) -> schemas.OrderResponse:
    order = services.create_order.execute(
        body.order_no,
        body.customer,
        body.cubicle_type,
        user=user,
        from_label_photo=body.from_label_photo,
        first_panel=body.first_panel,
        first_panel_from_label_photo=body.first_panel_from_label_photo,
    )
    response.headers["Location"] = f"/api/orders/{order.order_no}"
    return _order(response, order)


@router.get("/devices", tags=["devices"])
def search_devices(
    services: ServicesDep,
    user: CurrentUser,
    q: Annotated[str, Query(max_length=100, description="in the ID number, MLFB, serial number or yellow label")] = "",
    order_no: Annotated[str, Query(max_length=20, description="this order only")] = "",
    panel: Annotated[int | None, Query(ge=1, le=9999, description="the panel number, best with order_no")] = None,
    device_type: Annotated[DeviceType | None, Query()] = None,
) -> list[schemas.DeviceMatchResponse]:
    """Devices in every order that fit all the criteria given, each with its current values (brief 4.5).

    `q` needs 3 characters at least; shorter text finds nothing. With no criterion at all, nothing is found.
    At most 200, most recently changed orders first, then by panel and position. With only `order_no`, every
    device of that order: its panels and their devices with their values."""
    found = services.search_devices.execute(
        q, order_no=order_no, panel_number=panel, device_type=device_type.value if device_type else None
    )
    return [schemas.device_match_response(match) for match in found]


@router.get("/orders/{order_no}", tags=["orders"])
def get_order(order_no: str, services: ServicesDep, user: CurrentUser, response: Response) -> schemas.OrderResponse:
    return _current(services, response, order_no)


@router.post("/panel-labels/read", tags=["orders"])
def read_panel_label(
    file: Annotated[UploadFile, File(description="one photo of a panel's label")],
    services: ServicesDep,
    user: CurrentUser,
    turn: Annotated[int, Form(ge=0, le=3, description="quarter turns clockwise to stand it upright")] = 0,
) -> schemas.PanelLabelResponse:
    """Read the order number and the panel number from a panel's label, to fill in a form; nothing is stored.

    Each value says whether it was read reliably; the others are for a person to check. Takes a few seconds:
    the photo is read while the request waits (the first one also loads the OCR models).
    """
    if services.read_panel_label is None:
        raise ApiError(503, "panel_label_reading_off", "this server does not read photos")
    data = file.file.read(services.photo_max_bytes + 1)  # never read more than the limit into memory
    if len(data) > services.photo_max_bytes:
        raise InvalidPhoto(f"larger than {services.photo_max_bytes // (1024 * 1024)} MB")
    return schemas.PanelLabelResponse.of(services.read_panel_label.execute(data, turn))


@router.patch("/orders/{order_no}", tags=["orders"])
def edit_order(
    order_no: str,
    body: schemas.EditOrderRequest,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.OrderResponse:
    """Correct the customer or the cubicle type. The order number cannot change: delete the order instead."""
    services.edit_order.execute(order_no, body.customer, body.cubicle_type, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.delete("/orders/{order_no}", status_code=status.HTTP_204_NO_CONTENT, tags=["orders"])
def delete_order(order_no: str, services: ServicesDep, user: CurrentUser, version: ExpectedVersion) -> None:
    """Delete an order with its panels, devices, photos, readings and history.

    Refused while a breaker is approved (`409 order_has_approved_devices`, reopen it first) or still being read
    (`409 device_busy`).
    """
    services.delete_order.execute(order_no, user=user, expected_version=version)


@router.get("/orders/{order_no}/history", tags=["orders"])
def get_history(
    order_no: str, services: ServicesDep, user: CurrentUser, device_id: UUID | None = None
) -> list[schemas.HistoryEntryResponse]:
    """Who did what in the order, newest first (at most 200); only one device's entries with `device_id`."""
    return [schemas.history_entry_response(entry) for entry in services.get_history.execute(order_no, device_id)]


@router.get(
    "/orders/{order_no}/report.{file_format}",
    tags=["orders"],
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}, XLSX: {}}, "description": "The report file"}},
)
def get_report(order_no: str, file_format: str, services: ServicesDep, user: CurrentUser) -> Response:
    """The customer's list (PL) of the order as `xlsx` or `pdf`, made from the order as it is now.

    An order that is not ready gives a draft: the file name ends in `_DRAFT`, every page says so, and the
    `X-Report-Draft` header is `true`. Only approved values are printed.
    """
    report = services.make_report.execute(order_no, file_format, user=user)
    return Response(
        report.content,
        media_type=report.media_type,
        headers={
            # The name is built from a checked order number only, so it needs no quoting rules.
            "Content-Disposition": f'attachment; filename="{report.file_name}"',
            "Cache-Control": REPORT_CACHE,
            "X-Report-Draft": "true" if report.draft else "false",
        },
    )


# --- panels and devices -----------------------------------------------------------


@router.post("/orders/{order_no}/panels", status_code=status.HTTP_201_CREATED, tags=["panels"])
def add_panel(
    order_no: str,
    body: schemas.AddPanelRequest,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.OrderResponse:
    services.add_panel.execute(
        order_no, body.number, user=user, expected_version=version, from_label_photo=body.from_label_photo
    )
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/panels/{number}/no-devices", tags=["panels"])
def mark_panel_empty(
    order_no: str, number: int, services: ServicesDep, user: CurrentUser, version: ExpectedVersion, response: Response
) -> schemas.OrderResponse:
    services.mark_panel_empty.execute(order_no, number, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/panels/{number}/devices", status_code=status.HTTP_201_CREATED, tags=["devices"])
def add_device(
    order_no: str,
    number: int,
    body: schemas.AddDeviceRequest,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.CreatedDeviceResponse:
    device_id = services.add_device.execute(order_no, number, body.device_type, user=user, expected_version=version)
    return schemas.CreatedDeviceResponse(id=device_id, order=_current(services, response, order_no))


@router.delete("/orders/{order_no}/panels/{number}", tags=["panels"])
def remove_panel(
    order_no: str, number: int, services: ServicesDep, user: CurrentUser, version: ExpectedVersion, response: Response
) -> schemas.OrderResponse:
    """Remove a panel with its devices, their photos and readings.

    Refused while one of its devices is approved (`409 device_approved`, reopen it first) or still being read
    (`409 device_busy`).
    """
    services.remove_panel.execute(order_no, number, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.delete("/orders/{order_no}/devices/{device_id}", tags=["devices"])
def remove_device(
    order_no: str, device_id: UUID, services: ServicesDep, user: CurrentUser, version: ExpectedVersion, response: Response
) -> schemas.OrderResponse:
    """Remove a device with its photos and readings; refused like a panel's devices are."""
    services.remove_device.execute(order_no, device_id, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/devices/{device_id}/photos", tags=["devices"], status_code=202)
def upload_photos(
    order_no: str,
    device_id: UUID,
    files: Annotated[list[UploadFile], File(description="photos of the same device (PHOTOS_PER_UPLOAD at most)")],
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
    turns: Annotated[
        list[int] | None,
        Form(description="per photo, in order: quarter turns clockwise to store it upright (0-3); none: as taken"),
    ] = None,
) -> schemas.OrderResponse:
    if not 1 <= len(files) <= services.photos_per_upload:
        raise InvalidPhoto(f"send between 1 and {services.photos_per_upload} photos at once")
    if turns is not None and (len(turns) != len(files) or any(not 0 <= turn <= 3 for turn in turns)):
        raise InvalidPhoto("send one turn (0 to 3) per photo, or none")
    images = []
    for upload in files:
        data = upload.file.read(services.photo_max_bytes + 1)  # never read more than the limit into memory
        if len(data) > services.photo_max_bytes:
            raise InvalidPhoto(f"larger than {services.photo_max_bytes // (1024 * 1024)} MB")
        images.append(data)
    # 202: the photos are stored and queued; the reading worker reads them shortly after.
    # The answer shows them as "pending"; the screen asks again until they are read.
    services.add_device_photos.execute(
        order_no, device_id, images, user=user, expected_version=version, turns=turns
    )
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/devices/{device_id}/photos/{photo_id}/retry", tags=["devices"])
def retry_photo(
    order_no: str,
    device_id: UUID,
    photo_id: UUID,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.OrderResponse:
    """Queue a photo the reader gave up on for another try."""
    services.retry_photo_reading.execute(order_no, device_id, photo_id, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.delete("/orders/{order_no}/devices/{device_id}/photos/{photo_id}", tags=["devices"])
def remove_photo(
    order_no: str,
    device_id: UUID,
    photo_id: UUID,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.OrderResponse:
    """Remove a photo and everything read from it; the fields are decided again without it.

    Values a person confirmed stay. A photo still waiting to be read is refused (409 photo_being_read).
    """
    services.remove_photo.execute(order_no, device_id, photo_id, user=user, expected_version=version)
    return _current(services, response, order_no)


# --- review -------------------------------------------------------------------------


@router.put("/orders/{order_no}/devices/{device_id}/fields/{field_name}", tags=["review"])
def confirm_field(
    order_no: str,
    device_id: UUID,
    field_name: str,
    body: schemas.ConfirmFieldRequest,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.OrderResponse:
    services.confirm_field.execute(
        order_no,
        device_id,
        field_name,
        body.value,
        user,
        accept_invalid_format=body.accept_invalid_format,
        expected_version=version,
    )
    return _current(services, response, order_no)


@router.delete("/orders/{order_no}/devices/{device_id}/fields/{field_name}/confirmation", tags=["review"])
def undo_field_confirmation(
    order_no: str,
    device_id: UUID,
    field_name: str,
    services: ServicesDep,
    user: CurrentUser,
    version: ExpectedVersion,
    response: Response,
) -> schemas.OrderResponse:
    """Take a person's decision on a field back; the field is decided from its readings again."""
    services.undo_field_confirmation.execute(order_no, device_id, field_name, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/devices/{device_id}/approve", tags=["review"])
def approve_device(
    order_no: str, device_id: UUID, services: ServicesDep, user: CurrentUser, version: ExpectedVersion, response: Response
) -> schemas.OrderResponse:
    services.approve_device.execute(order_no, device_id, user, expected_version=version)
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/devices/{device_id}/reopen", tags=["review"])
def reopen_device(
    order_no: str, device_id: UUID, services: ServicesDep, user: CurrentUser, version: ExpectedVersion, response: Response
) -> schemas.OrderResponse:
    services.reopen_device.execute(order_no, device_id, user=user, expected_version=version)
    return _current(services, response, order_no)


@router.post("/orders/{order_no}/devices/{device_id}/second-opinion", tags=["review"])
def ask_second_opinion(
    order_no: str, device_id: UUID, services: ServicesDep, user: CurrentUser, version: ExpectedVersion, response: Response
) -> schemas.OrderResponse:
    """Ask the LLM again about the fields that need review, e.g. after it was busy or unreachable.

    Takes as long as the LLM needs (seconds per field). The answers, or why there are none, are in the
    device of the returned order (second_opinion_error).
    """
    if services.ask_second_opinion is None:
        raise ApiError(409, "second_opinion_off", "no LLM is configured for second opinions")
    services.ask_second_opinion.execute(order_no, device_id, by_person=True, expected_version=version)
    return _current(services, response, order_no)


# --- photos -------------------------------------------------------------------------


@router.get("/photos/{stored_name}", tags=["photos"], response_class=Response)
def get_photo(stored_name: str, services: ServicesDep, user: CurrentUser) -> Response:
    data = services.photos.load(stored_name)  # PhotoNotFound (404) for unknown or malformed names
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": PHOTO_CACHE})


@router.get("/photos/{stored_name}/crop", tags=["photos"], response_class=Response)
def get_photo_region(
    stored_name: str,
    services: ServicesDep,
    user: CurrentUser,
    x1: Annotated[int, Query(ge=0)],
    y1: Annotated[int, Query(ge=0)],
    x2: Annotated[int, Query(gt=0)],
    y2: Annotated[int, Query(gt=0)],
    turn: Annotated[int, Query(ge=0, le=3)] = 0,
) -> Response:
    """The region a value was read from, turned `turn` quarters clockwise so its text stands upright."""
    data = crop_jpeg(services.photos.load(stored_name), (x1, y1, x2, y2), turn)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": PHOTO_CACHE})
