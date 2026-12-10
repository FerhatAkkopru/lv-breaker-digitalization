"""Error answers, the demo sign-in and the If-Match rule, on a tiny app built for the test."""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.inbound.api.dependencies import CurrentUser, ExpectedVersion
from app.adapters.inbound.api.errors import add_error_handlers
from app.adapters.outbound.auth.demo_authenticator import DemoAuthenticator
from app.core.domain import errors


def client_raising(error: Exception) -> TestClient:
    app = FastAPI()
    add_error_handlers(app)

    @app.get("/boom")
    def boom():
        raise error

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (errors.OrderNotFound("1234567890"), 404, "not_found"),
        (errors.OrderAlreadyExists("1234567890"), 409, "already_exists"),
        (errors.DeviceNotReviewed(["id_no"]), 409, "fields_need_review"),
        (errors.InvalidFieldValue("id_no", "OE/1"), 422, "invalid_format"),
        (errors.InvalidPhoto("not a readable image"), 422, "invalid_photo"),
        (errors.NotAuthenticated(), 401, "not_authenticated"),
        (errors.InvalidOrderNumber("12AB"), 422, "invalid_value"),
        (errors.UnknownField("serial_no"), 404, "not_found"),
        (errors.DomainError("some other rule"), 400, "invalid_request"),  # any other rule falls back to 400
    ],
)
def test_domain_errors_become_http_answers(error, status, code):
    response = client_raising(error).get("/boom")
    assert response.status_code == status
    assert response.json()["error"] == code
    assert response.json()["message"] == str(error)


def test_conflict_answer_says_who_changed_the_order():
    changed_at = datetime(2026, 12, 10, 10, 2, tzinfo=UTC)
    response = client_raising(errors.ConcurrentModification("1234567890", "ali", changed_at)).get("/boom")

    assert response.status_code == 412
    assert response.json()["details"] == {"changed_by": "ali", "changed_at": "2026-12-10T10:02:00+00:00"}


def test_review_answer_lists_the_fields_left():
    response = client_raising(errors.DeviceNotReviewed(["id_no", "in_rating"])).get("/boom")
    assert response.json()["details"] == {"fields": ["id_no", "in_rating"]}


def test_unexpected_error_hides_its_internals():
    response = client_raising(RuntimeError("password=secret in SELECT ...")).get("/boom")
    assert response.status_code == 500
    assert response.json() == {"error": "internal_error", "message": "something went wrong on the server", "details": None}


# --- who is asking, and which version they saw -----------------------------


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    add_error_handlers(app)
    app.state.authenticator = DemoAuthenticator(["ali"])

    @app.post("/change")
    def change(user: CurrentUser, version: ExpectedVersion):
        return {"user": user, "version": version}

    return TestClient(app)


def test_change_with_user_and_version_goes_through(client):
    response = client.post("/change", headers={"Authorization": "Demo ali", "If-Match": '"7"'})
    assert response.json() == {"user": "ali", "version": 7}


def test_weak_etag_is_accepted(client):
    response = client.post("/change", headers={"Authorization": "Demo ali", "If-Match": 'W/"7"'})
    assert response.json()["version"] == 7


def test_change_without_if_match_is_refused(client):
    response = client.post("/change", headers={"Authorization": "Demo ali"})
    assert response.status_code == 428
    assert response.json()["error"] == "version_required"


def test_malformed_if_match_is_refused(client):
    response = client.post("/change", headers={"Authorization": "Demo ali", "If-Match": '"latest"'})
    assert response.status_code == 400


def test_change_without_sign_in_is_refused(client):
    response = client.post("/change", headers={"If-Match": '"7"'})
    assert response.status_code == 401
