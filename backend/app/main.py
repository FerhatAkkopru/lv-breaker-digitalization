"""Composition root: the one place that decides which adapter stands behind each port.

Everything else depends on ports; only this file names PostgreSQL, the disk, PaddleOCR and
the demo sign-in. Swapping one of them (a cloud bucket for photos, company SSO for sign-in)
means changing a line here, not the core.

Two processes are built here: the API (create) and the reading worker (build_reading_worker,
started by app/worker.py).

Run locally (database running, migrations applied):
    uv run --env-file ../.env uvicorn app.main:create --factory --reload
"""

import logging
import os
from datetime import timedelta

from fastapi import FastAPI

from app.adapters.inbound.api.app import create_app
from app.adapters.inbound.api.services import Services
from app.adapters.outbound.auth.demo_authenticator import DemoAuthenticator
from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader, PaddleTextRecognizer
from app.adapters.outbound.persistence.database import create_database_engine
from app.adapters.outbound.persistence.sql_order_repository import SqlOrderRepository
from app.adapters.outbound.persistence.sql_reading_queue import SqlReadingQueue
from app.adapters.outbound.storage.local_photo_storage import LocalPhotoStorage
from app.core.ports.ocr_reader import OcrReader
from app.core.use_cases.manage_orders import AddDevice, AddPanel, CreateOrder, MarkPanelEmpty
from app.core.use_cases.read_device_photos import ReadDevicePhotos
from app.core.use_cases.read_next_photo import ReadNextPhoto
from app.core.use_cases.read_photo import FailPhotoReading, ReadPhoto
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice
from app.core.use_cases.view_orders import GetOrder, ListOrders
from app.settings import Settings


def build_services(settings: Settings, *, ocr: OcrReader | None = None) -> Services:
    """Wire the real adapters into the use cases. `ocr` lets a test replace PaddleOCR."""
    orders = SqlOrderRepository(create_database_engine(settings.database_url))
    photos = LocalPhotoStorage(settings.photo_dir, max_bytes=settings.photo_max_bytes, max_side=settings.photo_max_side)
    reader = ocr or PaddleOcrReader()  # models load on the first upload, not at start-up

    return Services(
        authenticator=DemoAuthenticator(list(settings.demo_users)),
        photos=photos,
        list_orders=ListOrders(orders),
        get_order=GetOrder(orders),
        create_order=CreateOrder(orders),
        add_panel=AddPanel(orders),
        mark_panel_empty=MarkPanelEmpty(orders),
        add_device=AddDevice(orders),
        read_device_photos=ReadDevicePhotos(
            orders, photos, reader, vision=None, threshold=settings.ocr_confidence_threshold  # LLM comes on day 6
        ),
        confirm_field=ConfirmField(orders),
        approve_device=ApproveDevice(orders),
        reopen_device=ReopenDevice(orders),
        photos_per_upload=settings.photos_per_upload,
        photo_max_bytes=settings.photo_max_bytes,
    )


def build_ocr(settings: Settings) -> PaddleOcrReader:
    """PaddleOCR with the models and options from the settings; models load on warm_up() or first use."""
    return PaddleOcrReader(
        recognizer_factory=lambda: PaddleTextRecognizer(
            settings.ocr_detection_model,
            settings.ocr_recognition_model,
            settings.ocr_recognition_model_dir,
            enable_mkldnn=settings.ocr_enable_mkldnn,
        )
    )


def build_reading_worker(settings: Settings, *, ocr: OcrReader) -> ReadNextPhoto:
    """Wire one turn of the reading worker: queue -> read the photo -> save the readings."""
    engine = create_database_engine(settings.database_url)
    orders = SqlOrderRepository(engine)
    photos = LocalPhotoStorage(settings.photo_dir, max_bytes=settings.photo_max_bytes, max_side=settings.photo_max_side)
    return ReadNextPhoto(
        SqlReadingQueue(engine, lease=timedelta(minutes=settings.reading_lease_minutes)),
        ReadPhoto(orders, photos, ocr, vision=None, threshold=settings.ocr_confidence_threshold),  # LLM comes on day 6
        FailPhotoReading(orders),
        max_attempts=settings.reading_max_attempts,
    )


def create() -> FastAPI:
    """Application factory for uvicorn (--factory): settings are read when the server starts."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env(os.environ)
    ocr = build_ocr(settings)
    if settings.ocr_preload:
        # the server accepts requests only after this, so the first photo is as fast as the others;
        # the very first start downloads the models into the PADDLE_PDX_CACHE_HOME volume
        logging.getLogger(__name__).info("loading OCR models")
        ocr.warm_up()
    return create_app(build_services(settings, ocr=ocr))
