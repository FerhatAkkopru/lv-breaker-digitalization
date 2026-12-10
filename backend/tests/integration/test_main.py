"""The real wiring from main.py against PostgreSQL: API and reading worker -> use cases -> SQL and disk.

Only OCR is replaced, so no model is needed. Skipped without TEST_DATABASE_URL like the other
integration tests. All values are made up.
"""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.inbound.api.app import create_app
from app.core.domain.device_types import DeviceType
from app.core.ports.ocr_reader import DetectedField
from app.main import build_reading_worker, build_services
from app.settings import Settings
from tests.integration.conftest import TEST_DATABASE_URL

ALI = {"Authorization": "Demo ali"}


class OcrStandIn:
    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        return [DetectedField("id_no", "OE/123456789012", 0.99, False, b"crop", (10, 10, 120, 40))]


@pytest.fixture
def settings(engine, tmp_path) -> Settings:  # `engine` creates the tables in the test database
    return Settings.from_env({"DATABASE_URL": TEST_DATABASE_URL, "PHOTO_DIR": str(tmp_path)})


@pytest.fixture
def client(settings) -> TestClient:
    return TestClient(create_app(build_services(settings)))


def test_whole_flow_is_stored_in_postgresql(client, settings):
    created = client.post("/api/orders", json={"order_no": "1234567890", "customer": "Test customer"}, headers=ALI)
    assert created.headers["ETag"] == '"1"'

    panel = client.post("/api/orders/1234567890/panels", json={"number": 1}, headers={**ALI, "If-Match": '"1"'})
    device = client.post(
        "/api/orders/1234567890/panels/1/devices",
        json={"device_type": "circuit_breaker"},
        headers={**ALI, "If-Match": panel.headers["ETag"]},
    )
    buffer = BytesIO()
    Image.new("RGB", (200, 100), "white").save(buffer, format="JPEG")
    uploaded = client.post(
        f"/api/orders/1234567890/devices/{device.json()['id']}/photos",
        files=[("files", ("front.jpg", buffer.getvalue(), "image/jpeg"))],
        headers={**ALI, "If-Match": device.headers["ETag"]},
    )

    assert uploaded.status_code == 202

    worker = build_reading_worker(settings, ocr=OcrStandIn())  # what the worker process does
    while worker.execute() is not None:
        pass

    reloaded = client.get("/api/orders/1234567890", headers=ALI).json()
    fields = {f["name"]: f for f in reloaded["panels"][0]["devices"][0]["fields"]}
    assert fields["id_no"]["value"] == "OE/123456789012"
    assert fields["id_no"]["readings"][0]["box"] == [10, 10, 120, 40]
    assert reloaded["panels"][0]["devices"][0]["photos"][0]["status"] == "read"
    assert reloaded["last_changed_by"] == "OCR"  # the reading worker saved last

    [summary] = client.get("/api/orders", headers=ALI).json()
    assert (summary["panel_count"], summary["device_count"]) == (1, 1)


def test_stale_screen_is_refused_by_the_real_repository(client):
    client.post("/api/orders", json={"order_no": "1234567890"}, headers=ALI)
    client.post("/api/orders/1234567890/panels", json={"number": 1}, headers={**ALI, "If-Match": '"1"'})

    response = client.post("/api/orders/1234567890/panels", json={"number": 2}, headers={**ALI, "If-Match": '"1"'})

    assert response.status_code == 412
    assert response.json()["details"]["changed_by"] == "ali"
