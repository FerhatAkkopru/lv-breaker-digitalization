"""The whole flow over HTTP: create an order, add a device, upload photos, review, approve.

Real photo storage in a temporary folder, in-memory orders, and an OCR stand-in that "reads"
fixed values, so no model and no database are needed. All values are made up.
"""

from dataclasses import replace
from io import BytesIO
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.inbound.api.app import create_app
from app.adapters.inbound.api.services import Services
from app.adapters.outbound.auth.demo_authenticator import DemoAuthenticator
from app.adapters.outbound.report.pdf_report_writer import PdfReportWriter
from app.adapters.outbound.report.xlsx_report_writer import XlsxReportWriter
from app.adapters.outbound.storage.local_photo_storage import LocalPhotoStorage
from app.core.domain.device_types import DeviceType
from app.core.ports.ocr_reader import DetectedField
from app.core.use_cases.device_photos import AddDevicePhotos, RemovePhoto, RetryPhotoReading
from app.core.use_cases.make_report import MakeReport
from app.core.use_cases.manage_orders import (
    AddDevice,
    AddPanel,
    CreateOrder,
    DeleteOrder,
    EditOrder,
    MarkPanelEmpty,
    RemoveDevice,
    RemovePanel,
)
from app.core.use_cases.read_panel_label import ReadPanelLabel
from app.core.use_cases.read_photo import FailPhotoReading, ReadPhoto
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice, UndoFieldConfirmation
from app.core.use_cases.second_opinion import AskSecondOpinion
from app.core.use_cases.view_orders import GetHistory, GetOrder, ListOrders, SearchDevices
from tests.unit.core.fakes import FakeVisionReader, InMemoryOrderRepository

ORDER = "1234567890"
ALI = {"Authorization": "Demo ali"}
AYSE = {"Authorization": "Demo ayse"}


class PanelLabelStandIn:
    """Reads a panel label: the order number surely, the panel number not quite; remembers the photo's size."""

    size: tuple[int, int] | None = None

    def read_panel_label(self, image: bytes) -> list[DetectedField]:
        self.size = Image.open(BytesIO(image)).size
        return [
            DetectedField("order_no", "7024012345", 0.99, False, (0, 0, 100, 20)),
            DetectedField("panel_number", "12", 0.90, False, (0, 40, 100, 60)),
        ]


class OcrStandIn:
    """Reads the same values from every photo; the ID with low confidence so it needs review."""

    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        return [
            DetectedField("mlfb", "3WA1234-5AB67-8CD9", 0.99, False, (0, 0, 100, 20)),
            DetectedField("mlfb_options", "A12 B34", 0.99, False, (0, 20, 100, 40)),
            DetectedField("id_no", "OE/123456789012", 0.70, False, (10, 50, 190, 80)),
            DetectedField("in_rating", "1000A", 0.99, False, (0, 80, 60, 100)),
            DetectedField("yellow_label", "-QA1 / -ABC01", 0.99, False, (100, 80, 200, 120)),
        ]


def jpeg(size=(200, 150)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, "white").save(buffer, format="JPEG")
    return buffer.getvalue()


class Client(TestClient):
    """The API, plus `read_waiting()`, which does what the reading worker would do."""

    orders: InMemoryOrderRepository
    photos: LocalPhotoStorage

    def read_waiting(self) -> None:
        reader = ReadPhoto(self.orders, self.photos, OcrStandIn())
        order = self.orders.get(ORDER)
        for panel in order.panels.values():
            for device in panel.devices:
                for photo in device.photos_being_read:
                    reader.execute(ORDER, device.id, photo.id)


@pytest.fixture
def client(tmp_path) -> Client:
    orders = InMemoryOrderRepository()
    photos = LocalPhotoStorage(tmp_path)
    services = Services(
        authenticator=DemoAuthenticator(["ali", "ayse"]),
        photos=photos,
        list_orders=ListOrders(orders),
        get_order=GetOrder(orders),
        search_devices=SearchDevices(orders),
        get_history=GetHistory(orders),
        create_order=CreateOrder(orders),
        edit_order=EditOrder(orders),
        delete_order=DeleteOrder(orders, photos),
        add_panel=AddPanel(orders),
        mark_panel_empty=MarkPanelEmpty(orders),
        add_device=AddDevice(orders),
        remove_panel=RemovePanel(orders, photos),
        remove_device=RemoveDevice(orders, photos),
        add_device_photos=AddDevicePhotos(orders, photos),
        retry_photo_reading=RetryPhotoReading(orders),
        remove_photo=RemovePhoto(orders, photos),
        confirm_field=ConfirmField(orders),
        undo_field_confirmation=UndoFieldConfirmation(orders),
        approve_device=ApproveDevice(orders),
        reopen_device=ReopenDevice(orders),
        make_report=MakeReport(orders, [XlsxReportWriter(), PdfReportWriter()]),
        read_panel_label=ReadPanelLabel(PanelLabelStandIn(), photos),
    )
    client = Client(create_app(services))
    client.orders, client.photos, client.services = orders, photos, services
    return client


def as_ali(etag: str) -> dict:
    return {**ALI, "If-Match": etag}


def order_with_device(client) -> tuple[str, str]:
    """Creates order, panel 1 and a breaker; returns (device id, current ETag)."""
    created = client.post("/api/orders", json={"order_no": ORDER, "customer": "Test customer"}, headers=ALI)
    panel = client.post(f"/api/orders/{ORDER}/panels", json={"number": 1}, headers=as_ali(created.headers["ETag"]))
    device = client.post(
        f"/api/orders/{ORDER}/panels/1/devices",
        json={"device_type": "circuit_breaker"},
        headers=as_ali(panel.headers["ETag"]),
    )
    return device.json()["id"], device.headers["ETag"]


def upload(client, device_id, etag, *photos) -> object:
    files = [("files", (f"photo{i}.jpg", data, "image/jpeg")) for i, data in enumerate(photos)]
    return client.post(f"/api/orders/{ORDER}/devices/{device_id}/photos", files=files, headers=as_ali(etag))


def device_of(order_json: dict) -> dict:
    return order_json["panels"][0]["devices"][0]


# --- basics -----------------------------------------------------------------------


def test_health_needs_no_sign_in(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_me_names_the_signed_in_user_as_listed(client):
    answer = client.get("/api/me", headers={"Authorization": "Demo ALI"})
    assert answer.status_code == 200
    assert answer.json() == {"name": "ali"}


def test_me_without_sign_in_is_401(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Demo nobody"}).status_code == 401


def test_openapi_documents_the_error_shape_instead_of_fastapis_own(client):
    schema = client.get("/openapi.json").json()
    assert "ErrorResponse" in schema["components"]["schemas"]
    assert "HTTPValidationError" not in schema["components"]["schemas"]
    create = schema["paths"]["/api/orders"]["post"]["responses"]
    assert create["422"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/ErrorResponse"}


def test_everything_else_needs_sign_in(client):
    response = client.get("/api/orders")
    assert response.status_code == 401
    assert response.json()["error"] == "not_authenticated"


def test_created_order_comes_back_with_its_version_as_etag(client):
    response = client.post("/api/orders", json={"order_no": ORDER}, headers=ALI)

    assert response.status_code == 201
    assert response.headers["ETag"] == '"1"'
    assert response.headers["Location"] == f"/api/orders/{ORDER}"
    assert response.json()["last_changed_by"] == "ali"


def test_unknown_order_is_404(client):
    assert client.get(f"/api/orders/{ORDER}", headers=ALI).status_code == 404


def test_invalid_order_number_is_refused(client):
    response = client.post("/api/orders", json={"order_no": "12AB"}, headers=ALI)
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_value"


def test_extra_fields_in_a_request_are_refused(client):
    response = client.post("/api/orders", json={"order_no": ORDER, "version": 99}, headers=ALI)
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_request"


def test_order_list(client):
    order_with_device(client)
    [summary] = client.get("/api/orders", headers=ALI).json()
    assert (summary["order_no"], summary["panel_count"], summary["device_count"]) == (ORDER, 1, 1)


# --- the version rule -------------------------------------------------------------


def test_change_without_if_match_is_refused(client):
    client.post("/api/orders", json={"order_no": ORDER}, headers=ALI)
    response = client.post(f"/api/orders/{ORDER}/panels", json={"number": 1}, headers=ALI)
    assert response.status_code == 428


def test_change_from_an_old_screen_is_refused_and_says_who_changed_it(client):
    device_id, etag = order_with_device(client)
    # Ayse and Ali both look at the same version; Ali confirms first
    client.put(
        f"/api/orders/{ORDER}/devices/{device_id}/fields/in_rating",
        json={"value": "1250A"},
        headers=as_ali(etag),
    )
    response = client.put(
        f"/api/orders/{ORDER}/devices/{device_id}/fields/in_rating",
        json={"value": "1000A"},
        headers={**AYSE, "If-Match": etag},
    )

    assert response.status_code == 412
    assert response.json()["details"]["changed_by"] == "ali"
    fields = {f["name"]: f for f in device_of(client.get(f"/api/orders/{ORDER}", headers=AYSE).json())["fields"]}
    assert fields["in_rating"]["value"] == "1250A"


# --- photos and review ------------------------------------------------------------


def test_upload_answers_at_once_with_the_photos_waiting_to_be_read(client):
    device_id, etag = order_with_device(client)
    response = upload(client, device_id, etag, jpeg(), jpeg())

    assert response.status_code == 202
    photos = device_of(response.json())["photos"]
    assert [(p["status"], p["error"]) for p in photos] == [("pending", None), ("pending", None)]


def test_photos_turned_on_the_screen_are_stored_turned(client):
    device_id, etag = order_with_device(client)
    files = [("files", (f"photo{i}.jpg", jpeg(), "image/jpeg")) for i in range(2)]
    url = f"/api/orders/{ORDER}/devices/{device_id}/photos"

    wrong = client.post(url, files=files, data={"turns": ["1"]}, headers=as_ali(etag))  # one turn for two photos
    assert wrong.status_code == 422
    response = client.post(url, files=files, data={"turns": ["1", "0"]}, headers=as_ali(etag))

    assert response.status_code == 202
    first, second = (client.photos.load(p["url"].rsplit("/", 1)[1]) for p in device_of(response.json())["photos"])
    assert Image.open(BytesIO(first)).size == (150, 200)  # the 200x150 photo turned a quarter
    assert Image.open(BytesIO(second)).size == (200, 150)


def test_read_photos_show_their_readings_and_each_reading_points_to_its_region(client):
    device_id, etag = order_with_device(client)
    upload(client, device_id, etag, jpeg(), jpeg())
    client.read_waiting()

    device = device_of(client.get(f"/api/orders/{ORDER}", headers=ALI).json())
    assert [p["status"] for p in device["photos"]] == ["read", "read"]
    assert device["fields_needing_review"] == ["id_no"]  # 0.70 confidence and no LLM
    id_reading = next(f for f in device["fields"] if f["name"] == "id_no")["readings"][0]
    assert id_reading["box"] == [10, 50, 190, 80]

    region = client.get(id_reading["crop_url"], headers=ALI)
    assert region.status_code == 200
    assert Image.open(BytesIO(region.content)).size == (180, 30)

    photo = client.get(device["photos"][0]["url"], headers=ALI)
    assert photo.headers["content-type"] == "image/jpeg"


def test_file_that_is_not_an_image_is_refused(client):
    device_id, etag = order_with_device(client)
    response = upload(client, device_id, etag, b"<html>not a photo</html>")
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_photo"


def test_too_many_photos_at_once_are_refused(client):
    device_id, etag = order_with_device(client)
    assert upload(client, device_id, etag, *[jpeg()] * 6).status_code == 422


def test_region_outside_the_photo_is_refused(client):
    device_id, etag = order_with_device(client)
    name = device_of(upload(client, device_id, etag, jpeg()).json())["photos"][0]["url"].rsplit("/", 1)[1]
    response = client.get(f"/api/photos/{name}/crop?x1=0&y1=0&x2=999&y2=10", headers=ALI)
    assert response.status_code == 422


def test_photo_names_the_storage_did_not_make_are_404(client):
    assert client.get("/api/photos/..%2F..%2Fetc%2Fpasswd", headers=ALI).status_code == 404


def test_device_cannot_be_approved_while_its_photos_are_being_read(client):
    device_id, etag = order_with_device(client)
    etag = upload(client, device_id, etag, jpeg()).headers["ETag"]

    refused = client.post(f"/api/orders/{ORDER}/devices/{device_id}/approve", headers=as_ali(etag))
    assert refused.status_code == 409
    assert (refused.json()["error"], refused.json()["details"]) == ("photos_being_read", {"count": 1})


def test_a_photo_the_reader_gave_up_on_can_be_tried_again(client):
    device_id, etag = order_with_device(client)
    photo_id = device_of(upload(client, device_id, etag, jpeg()).json())["photos"][0]["id"]
    FailPhotoReading(client.orders).execute(ORDER, UUID(device_id), UUID(photo_id), "OCR crashed")

    current = client.get(f"/api/orders/{ORDER}", headers=ALI)
    assert device_of(current.json())["photos"][0] | {"url": None} == {
        "id": photo_id, "url": None, "status": "failed", "error": "OCR crashed"
    }
    url = f"/api/orders/{ORDER}/devices/{device_id}/photos/{photo_id}/retry"
    retried = client.post(url, headers=as_ali(current.headers["ETag"]))

    assert retried.status_code == 200
    assert device_of(retried.json())["photos"][0]["status"] == "pending"
    again = client.post(url, headers=as_ali(retried.headers["ETag"]))
    assert (again.status_code, again.json()["error"]) == (409, "photo_not_failed")


def test_a_photo_can_be_removed_once_it_is_read(client):
    device_id, etag = order_with_device(client)
    uploaded = upload(client, device_id, etag, jpeg())
    photo_id = device_of(uploaded.json())["photos"][0]["id"]
    url = f"/api/orders/{ORDER}/devices/{device_id}/photos/{photo_id}"

    waiting = client.delete(url, headers=as_ali(uploaded.headers["ETag"]))
    assert (waiting.status_code, waiting.json()["error"]) == (409, "photo_being_read")

    client.read_waiting()
    current = client.get(f"/api/orders/{ORDER}", headers=ALI)
    id_no = next(f for f in device_of(current.json())["fields"] if f["name"] == "id_no")
    assert id_no["readings"] != []  # read from this photo
    removed = client.delete(url, headers=as_ali(current.headers["ETag"]))

    assert removed.status_code == 200
    device = device_of(removed.json())
    assert device["photos"] == []
    assert all(field["readings"] == [] for field in device["fields"])
    assert client.delete(url, headers=ALI).status_code == 428  # without If-Match


def test_device_is_approved_only_after_the_open_field_is_confirmed(client):
    device_id, etag = order_with_device(client)
    upload(client, device_id, etag, jpeg())
    client.read_waiting()
    etag = client.get(f"/api/orders/{ORDER}", headers=ALI).headers["ETag"]

    refused = client.post(f"/api/orders/{ORDER}/devices/{device_id}/approve", headers=as_ali(etag))
    assert refused.status_code == 409
    assert refused.json()["details"] == {"fields": ["id_no"]}

    confirmed = client.put(
        f"/api/orders/{ORDER}/devices/{device_id}/fields/id_no",
        json={"value": "OE/123456789012"},
        headers=as_ali(etag),
    )
    approved = client.post(
        f"/api/orders/{ORDER}/devices/{device_id}/approve", headers=as_ali(confirmed.headers["ETag"])
    )

    assert approved.status_code == 200
    assert device_of(approved.json())["status"] == "approved"
    assert approved.json()["is_ready_for_report"]


def test_the_details_of_an_order_can_be_corrected(client):
    created = client.post("/api/orders", json={"order_no": ORDER, "customer": "Old"}, headers=ALI)

    edited = client.patch(
        f"/api/orders/{ORDER}",
        json={"customer": "New", "cubicle_type": "S8"},
        headers=as_ali(created.headers["ETag"]),
    )

    assert edited.status_code == 200
    assert (edited.json()["customer"], edited.json()["cubicle_type"]) == ("New", "S8")
    number = client.patch(f"/api/orders/{ORDER}", json={"order_no": "1"}, headers=as_ali(edited.headers["ETag"]))
    assert number.status_code == 422  # the order number is not editable


def test_an_order_can_be_deleted(client):
    device_id, etag = order_with_device(client)

    assert client.delete(f"/api/orders/{ORDER}", headers=ALI).status_code == 428  # without If-Match
    deleted = client.delete(f"/api/orders/{ORDER}", headers=as_ali(etag))

    assert deleted.status_code == 204
    assert client.get(f"/api/orders/{ORDER}", headers=ALI).status_code == 404
    assert client.delete(f"/api/orders/{ORDER}", headers=as_ali(etag)).status_code == 404


def test_a_panel_label_photo_fills_in_the_order_and_panel_number_without_being_stored(client, tmp_path):
    files = {"file": ("label.jpg", jpeg(), "image/jpeg")}

    read = client.post("/api/panel-labels/read", files=files, data={"turn": "1"}, headers=ALI)

    assert read.status_code == 200
    assert read.json()["order_no"] == {"value": "7024012345", "confidence": 0.99, "corrected": False, "reliable": True}
    assert (read.json()["panel_number"]["value"], read.json()["panel_number"]["reliable"]) == ("12", False)
    assert client.services.read_panel_label._reader.size == (150, 200)  # the 200x150 photo turned a quarter
    assert list(tmp_path.iterdir()) == []  # not stored
    assert client.post("/api/panel-labels/read", files=files).status_code == 401  # signed in only


def test_the_history_says_when_a_number_was_kept_as_read_from_a_panel_label(client):
    created = client.post("/api/orders", json={"order_no": ORDER, "from_label_photo": True}, headers=ALI)
    with_panel = client.post(
        f"/api/orders/{ORDER}/panels",
        json={"number": 12, "from_label_photo": True},
        headers=as_ali(created.headers["ETag"]),
    )
    client.post(f"/api/orders/{ORDER}/panels", json={"number": 13}, headers=as_ali(with_panel.headers["ETag"]))

    history = client.get(f"/api/orders/{ORDER}/history", headers=ALI).json()

    details = {(entry["action"], entry.get("panel_number")): entry["detail"] for entry in history}
    read = "number read from a photo of the panel label"
    assert details == {("order_created", None): read, ("panel_added", 12): read, ("panel_added", 13): None}


def test_an_order_is_created_with_the_panel_of_the_label_it_was_read_from(client):
    created = client.post(
        "/api/orders",
        json={"order_no": ORDER, "from_label_photo": True, "first_panel": 2, "first_panel_from_label_photo": True},
        headers=ALI,
    )

    assert created.status_code == 201
    assert [panel["number"] for panel in created.json()["panels"]] == [2]
    history = client.get(f"/api/orders/{ORDER}/history", headers=ALI).json()
    assert ("panel_added", 2, "number read from a photo of the panel label") in {
        (entry["action"], entry.get("panel_number"), entry["detail"]) for entry in history
    }


def test_without_ocr_the_api_says_it_does_not_read_panel_labels(client):
    no_ocr = Client(create_app(replace(client.services, read_panel_label=None)))

    read = no_ocr.post("/api/panel-labels/read", files={"file": ("l.jpg", jpeg(), "image/jpeg")}, headers=ALI)

    assert (read.status_code, read.json()["error"]) == (503, "panel_label_reading_off")


def test_a_decision_on_a_field_can_be_taken_back(client):
    device_id, etag = order_with_device(client)
    url = f"/api/orders/{ORDER}/devices/{device_id}/fields/id_no"
    confirmed = client.put(url, json={"value": "OE/123456789012"}, headers=as_ali(etag))

    undone = client.delete(f"{url}/confirmation", headers=as_ali(confirmed.headers["ETag"]))

    assert undone.status_code == 200
    id_no = next(f for f in device_of(undone.json())["fields"] if f["name"] == "id_no")
    assert (id_no["status"], id_no["value"], id_no["confirmed_by"]) == ("needs_review", None, None)
    again = client.delete(f"{url}/confirmation", headers=as_ali(undone.headers["ETag"]))
    assert (again.status_code, again.json()["error"]) == (409, "field_not_confirmed")
    assert client.delete(f"{url}/confirmation", headers=ALI).status_code == 428  # without If-Match


def test_value_with_the_wrong_format_needs_explicit_acceptance(client):
    device_id, etag = order_with_device(client)
    url = f"/api/orders/{ORDER}/devices/{device_id}/fields/id_no"

    refused = client.put(url, json={"value": "OE/1"}, headers=as_ali(etag))
    assert refused.status_code == 422
    assert refused.json()["error"] == "invalid_format"

    accepted = client.put(url, json={"value": "OE/1", "accept_invalid_format": True}, headers=as_ali(etag))
    field = next(f for f in device_of(accepted.json())["fields"] if f["name"] == "id_no")
    assert (field["status"], field["format_override"], field["valid_format"]) == ("confirmed", True, False)


# --- second opinion -----------------------------------------------------------------


def read_device(client) -> tuple[str, str]:
    """A breaker with one photo read by the OCR stand-in (ID needs review); returns (device id, ETag)."""
    device_id, etag = order_with_device(client)
    upload(client, device_id, etag, jpeg())
    client.read_waiting()
    return device_id, client.get(f"/api/orders/{ORDER}", headers=ALI).headers["ETag"]


def test_asking_again_without_an_llm_says_so(client):
    device_id, etag = read_device(client)
    answer = client.post(f"/api/orders/{ORDER}/devices/{device_id}/second-opinion", headers=as_ali(etag))
    assert answer.status_code == 409
    assert answer.json()["error"] == "second_opinion_off"


def test_asking_again_shows_the_answer_or_why_there_is_none(client):
    vision = FakeVisionReader(unavailable="the LLM cannot be reached")
    client.app.state.services = replace(
        client.app.state.services, ask_second_opinion=AskSecondOpinion(client.orders, client.photos, vision)
    )

    device_id, etag = read_device(client)
    first = client.post(f"/api/orders/{ORDER}/devices/{device_id}/second-opinion", headers=as_ali(etag))
    assert first.status_code == 200
    assert device_of(first.json())["second_opinion_error"] == "the LLM cannot be reached"

    vision.unavailable = None
    vision._answers = {}  # the LLM answers but cannot read it: no error, no reading
    second = client.post(
        f"/api/orders/{ORDER}/devices/{device_id}/second-opinion", headers=as_ali(first.headers["ETag"])
    )
    assert device_of(second.json())["second_opinion_error"] is None


def test_asking_again_from_an_outdated_screen_is_refused(client):
    client.app.state.services = replace(
        client.app.state.services, ask_second_opinion=AskSecondOpinion(client.orders, client.photos, FakeVisionReader())
    )
    device_id, etag = read_device(client)
    stale = '"0"'
    answer = client.post(f"/api/orders/{ORDER}/devices/{device_id}/second-opinion", headers=as_ali(stale))
    assert answer.status_code == 412
    assert client.post(f"/api/orders/{ORDER}/devices/{device_id}/second-opinion", headers=ALI).status_code == 428


# --- report ---------------------------------------------------------------------


def test_the_report_downloads_as_pdf_and_as_excel_and_is_never_cached(client):
    order_with_device(client)  # its breaker is not approved: the report is a draft

    pdf = client.get(f"/api/orders/{ORDER}/report.pdf", headers=ALI)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert pdf.headers["content-disposition"] == f'attachment; filename="{ORDER}_PL_DRAFT.pdf"'
    assert pdf.headers["cache-control"] == "no-store"
    assert pdf.headers["x-report-draft"] == "true"

    xlsx = client.get(f"/api/orders/{ORDER}/report.xlsx", headers=ALI)
    assert xlsx.status_code == 200
    assert xlsx.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml")
    assert xlsx.content.startswith(b"PK")  # an .xlsx is a zip file


def test_a_report_needs_sign_in_a_known_order_and_a_known_format(client):
    order_with_device(client)

    assert client.get(f"/api/orders/{ORDER}/report.pdf").status_code == 401
    assert client.get("/api/orders/1234567899/report.pdf", headers=ALI).status_code == 404
    unknown = client.get(f"/api/orders/{ORDER}/report.csv", headers=ALI)
    assert (unknown.status_code, unknown.json()["details"]) == (404, {"available": ["pdf", "xlsx"]})


# --- removing panels and devices ------------------------------------------------


def test_a_device_and_a_panel_can_be_removed_with_their_photos(client):
    device_id, etag = order_with_device(client)
    uploaded = upload(client, device_id, etag, jpeg())
    client.read_waiting()
    stored = device_of(uploaded.json())["photos"][0]["url"].rsplit("/", 1)[1]
    current = client.get(f"/api/orders/{ORDER}", headers=ALI)

    removed = client.delete(f"/api/orders/{ORDER}/devices/{device_id}", headers=as_ali(current.headers["ETag"]))
    assert removed.status_code == 200
    assert removed.json()["panels"][0]["devices"] == []
    assert client.get(f"/api/photos/{stored}", headers=ALI).status_code == 404  # the file went too

    gone = client.delete(f"/api/orders/{ORDER}/panels/1", headers=as_ali(removed.headers["ETag"]))
    assert (gone.status_code, gone.json()["panels"]) == (200, [])


def test_a_device_still_being_read_is_not_removed(client):
    device_id, etag = order_with_device(client)
    uploaded = upload(client, device_id, etag, jpeg())

    refused = client.delete(f"/api/orders/{ORDER}/devices/{device_id}", headers=as_ali(uploaded.headers["ETag"]))
    assert (refused.status_code, refused.json()["error"]) == (409, "device_busy")
    refused = client.delete(f"/api/orders/{ORDER}/panels/1", headers=as_ali(uploaded.headers["ETag"]))
    assert (refused.status_code, refused.json()["error"]) == (409, "device_busy")


# --- search ---------------------------------------------------------------------


def test_a_device_is_found_by_part_of_its_id(client):
    device_id, etag = order_with_device(client)
    client.put(
        f"/api/orders/{ORDER}/devices/{device_id}/fields/id_no", json={"value": "OE/123456789012"}, headers=as_ali(etag)
    )

    found = client.get("/api/devices", params={"q": "456789"}, headers=ALI)
    assert found.status_code == 200
    assert found.json() == [{
        "order_no": ORDER, "customer": "Test customer", "panel_number": 1, "device_number": 1,
        "device_id": device_id, "device_type": "circuit_breaker", "approved": False,
        "field": "id_no", "value": "OE/123456789012",
        "values": [{"name": "id_no", "label": "ID number", "value": "OE/123456789012"}],
    }]
    assert client.get("/api/devices", params={"q": "45"}, headers=ALI).json() == []  # too short
    assert client.get("/api/devices", params={"q": "456789"}).status_code == 401


def test_devices_are_listed_by_order_panel_and_type(client):
    device_id, etag = order_with_device(client)  # a circuit breaker in panel 1

    def found(**params) -> list[str]:
        return [match["device_id"] for match in client.get("/api/devices", params=params, headers=ALI).json()]

    assert found(order_no=ORDER, panel=1, device_type="circuit_breaker") == [device_id]
    assert found(order_no=ORDER) == [device_id]  # every device of the order
    assert found(order_no=ORDER[-4:]) == []  # the order is chosen, not searched for
    assert found(panel=2) == []
    assert found(device_type="voltage_transformer") == []
    assert found() == []  # no criterion: nothing, not every device
    assert client.get("/api/devices", params={"device_type": "toaster"}, headers=ALI).status_code == 422



# --- history --------------------------------------------------------------------


def test_the_history_lists_who_did_what_and_can_be_narrowed_to_a_device(client):
    device_id, etag = order_with_device(client)
    client.post(f"/api/orders/{ORDER}/devices/{device_id}/approve", headers=as_ali(etag))  # refused: no entry
    client.get(f"/api/orders/{ORDER}/report.pdf", headers=AYSE)

    history = client.get(f"/api/orders/{ORDER}/history", headers=ALI)
    assert history.status_code == 200
    assert [(e["user"], e["action"], e["detail"]) for e in history.json()] == [
        ("ayse", "report_downloaded", "pdf, draft"),
        ("ali", "device_added", None),
        ("ali", "panel_added", None),
        ("ali", "order_created", None),
    ]
    device_only = client.get(f"/api/orders/{ORDER}/history", params={"device_id": device_id}, headers=ALI).json()
    assert [e["action"] for e in device_only] == ["device_added"]
    assert client.get("/api/orders/1234567899/history", headers=ALI).status_code == 404


# --- security headers -----------------------------------------------------------


def test_every_api_answer_carries_the_security_headers_and_is_not_cached(client):
    for response in (client.get("/api/health"), client.get("/api/me"), client.get("/api/orders", headers=ALI)):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["cache-control"] == "no-store"
