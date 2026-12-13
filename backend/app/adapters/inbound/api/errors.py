"""Turns errors into HTTP answers the screen can act on.

Every answer has the same shape: {"error": <stable code>, "message": <readable sentence>, "details": ...}.
Business rule violations come from the domain; the table below decides which HTTP status each gets.
Anything unexpected becomes a plain 500 without internals: no stack trace or SQL reaches the client,
the details go to the server log only.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.domain import errors

logger = logging.getLogger(__name__)

# (status, code) per domain error; the first matching class wins, so subclasses come first
STATUS_BY_ERROR: list[tuple[type[errors.DomainError], int, str]] = [
    (errors.NotAuthenticated, 401, "not_authenticated"),
    (errors.OrderNotFound, 404, "not_found"),
    (errors.PanelNotFound, 404, "not_found"),
    (errors.DeviceNotFound, 404, "not_found"),
    (errors.PhotoNotFound, 404, "not_found"),
    (errors.UnknownPhoto, 404, "not_found"),
    (errors.UnknownField, 404, "not_found"),
    (errors.UnknownReportFormat, 404, "not_found"),
    (errors.ConcurrentModification, 412, "concurrent_modification"),
    (errors.OrderAlreadyExists, 409, "already_exists"),
    (errors.DuplicatePanel, 409, "already_exists"),
    (errors.DeviceNotReviewed, 409, "fields_need_review"),
    (errors.DeviceAlreadyApproved, 409, "device_approved"),
    (errors.PanelMarkedEmpty, 409, "panel_marked_empty"),
    (errors.PanelHasDevices, 409, "panel_has_devices"),
    (errors.PhotosStillBeingRead, 409, "photos_being_read"),
    (errors.PhotoBeingRead, 409, "photo_being_read"),
    (errors.DeviceBusy, 409, "device_busy"),
    (errors.PhotoNotFailed, 409, "photo_not_failed"),
    (errors.PhotoNotPending, 409, "photo_not_pending"),
    (errors.FieldNotConfirmed, 409, "field_not_confirmed"),
    (errors.OrderHasApprovedDevices, 409, "order_has_approved_devices"),
    (errors.InvalidFieldValue, 422, "invalid_format"),
    (errors.MissingRequiredValue, 422, "value_required"),
    (errors.InvalidPhoto, 422, "invalid_photo"),
    (errors.InvalidOrderNumber, 422, "invalid_value"),
    (errors.InvalidPanelNumber, 422, "invalid_value"),
    (errors.DomainError, 400, "invalid_request"),
]


class ApiError(Exception):
    """An error found by the API layer itself, e.g. a missing If-Match header."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": code, "message": message, "details": details}


def _details(error: errors.DomainError) -> dict | None:
    if isinstance(error, errors.ConcurrentModification):
        return {
            "changed_by": error.changed_by,
            "changed_at": error.changed_at.isoformat() if error.changed_at else None,
        }
    if isinstance(error, errors.DeviceNotReviewed):
        return {"fields": error.fields}
    if isinstance(error, errors.PhotosStillBeingRead):
        return {"count": error.count}
    if isinstance(error, errors.UnknownReportFormat):
        return {"available": error.available}
    return None


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(errors.DomainError)
    async def domain_error(request: Request, error: errors.DomainError) -> JSONResponse:
        status, code = next((s, c) for kind, s, c in STATUS_BY_ERROR if isinstance(error, kind))
        return JSONResponse(error_body(code, str(error), _details(error)), status_code=status)

    @app.exception_handler(ApiError)
    async def api_error(request: Request, error: ApiError) -> JSONResponse:
        return JSONResponse(error_body(error.code, error.message), status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        problems = [
            {"field": ".".join(str(part) for part in item["loc"][1:]), "problem": item["msg"]}
            for item in error.errors()
        ]
        return JSONResponse(
            error_body("invalid_request", "the request is not valid", {"problems": problems}), status_code=422
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.exception("unexpected error on %s %s", request.method, request.url.path)
        return JSONResponse(error_body("internal_error", "something went wrong on the server"), status_code=500)
