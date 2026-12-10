"""Values every request handler needs: who is asking, and which version of the order they saw."""

from typing import Annotated

from fastapi import Depends, Header, Request, Security
from fastapi.security import APIKeyHeader

from app.adapters.inbound.api.errors import ApiError

# Declared as a security scheme so the /docs page shows an "Authorize" button (type: Demo ali)
authorization_header = APIKeyHeader(name="Authorization", auto_error=False, description="Demo <name>, e.g. Demo ali")


def get_current_user(request: Request, authorization: Annotated[str | None, Security(authorization_header)]) -> str:
    """The user's name; NotAuthenticated (401) if the Authorization header is missing or not accepted."""
    return request.app.state.authenticator.authenticate(authorization)


def get_expected_version(if_match: Annotated[str | None, Header()] = None) -> int:
    """The order version the screen was showing, sent back as If-Match with the ETag it received.

    A change without it is refused (428): every change must say which state it was decided on,
    so a decision made on an old screen cannot overwrite a newer value.
    """
    if if_match is None:
        raise ApiError(428, "version_required", "send If-Match with the ETag of the order you are looking at")
    tag = if_match.strip().removeprefix("W/").strip('"')
    if not tag.isdigit():
        raise ApiError(400, "invalid_if_match", f"If-Match must be an ETag such as \"7\", got {if_match!r}")
    return int(tag)


def etag(version: int) -> str:
    return f'"{version}"'


CurrentUser = Annotated[str, Depends(get_current_user)]
ExpectedVersion = Annotated[int, Depends(get_expected_version)]
