"""Composition root: the one place that decides which adapter stands behind each port.

Everything else depends on ports; only this file names PostgreSQL, the disk, PaddleOCR, Pydantic AI and
the demo sign-in. Swapping one of them (a cloud bucket for photos, company SSO for sign-in)
means changing a line here, not the core.

Two processes are built here: the API (create) and the reading worker (build_reading_worker,
started by app/worker.py).

Run locally (database running, migrations applied):
    uv run --env-file ../.env uvicorn app.main:create --factory --reload
"""

import logging
import os
import threading
from datetime import timedelta

import pydantic_ai
from fastapi import FastAPI

from app.adapters.inbound.api.app import create_app
from app.adapters.inbound.api.services import Services
from app.adapters.outbound.auth.demo_authenticator import DemoAuthenticator
from app.adapters.outbound.llm.pydantic_ai_vision_reader import PydanticAiVisionReader
from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader, PaddleTextRecognizer
from app.adapters.outbound.persistence.database import create_database_engine
from app.adapters.outbound.persistence.sql_order_repository import SqlOrderRepository
from app.adapters.outbound.persistence.sql_reading_queue import SqlReadingQueue
from app.adapters.outbound.report.pdf_report_writer import PdfReportWriter
from app.adapters.outbound.report.xlsx_report_writer import XlsxReportWriter
from app.adapters.outbound.storage.local_photo_storage import LocalPhotoStorage
from app.core.ports.ocr_reader import OcrReader
from app.core.ports.vision_reader import VisionReader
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
from app.core.use_cases.read_next_photo import ReadNextPhoto
from app.core.use_cases.read_panel_label import ReadPanelLabel
from app.core.use_cases.read_photo import FailPhotoReading, ReadPhoto
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice, UndoFieldConfirmation
from app.core.use_cases.second_opinion import AskSecondOpinion
from app.core.use_cases.view_orders import GetHistory, GetOrder, ListOrders, SearchDevices
from app.settings import Settings

log = logging.getLogger(__name__)


def build_services(settings: Settings, panel_labels: PaddleOcrReader | None = None) -> Services:
    """Wire the real adapters into the API's use cases.

    Device photos are read by the reading worker, never here. The API reads one kind of photo itself: a
    panel's label, to fill in the form for a new order or panel while the person waits (models load on the
    first such photo unless create() has loaded them already). It talks to the LLM only when a person asks
    again for a second opinion.
    """
    orders = SqlOrderRepository(create_database_engine(settings.database_url))
    photos = LocalPhotoStorage(settings.photo_dir, max_bytes=settings.photo_max_bytes, max_side=settings.photo_max_side)
    vision = build_vision(settings)

    return Services(
        authenticator=DemoAuthenticator(list(settings.demo_users)),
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
        remove_photo=RemovePhoto(orders, photos, settings.ocr_confidence_threshold),
        confirm_field=ConfirmField(orders),
        undo_field_confirmation=UndoFieldConfirmation(orders, settings.ocr_confidence_threshold),
        approve_device=ApproveDevice(orders),
        reopen_device=ReopenDevice(orders),
        make_report=MakeReport(orders, [XlsxReportWriter(), PdfReportWriter()]),
        ask_second_opinion=(
            AskSecondOpinion(orders, photos, vision, settings.ocr_confidence_threshold) if vision else None
        ),
        read_panel_label=ReadPanelLabel(panel_labels or build_ocr(settings), photos, settings.ocr_confidence_threshold),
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
            detection_max_side=settings.ocr_detection_max_side,
        )
    )


def build_vision(settings: Settings) -> VisionReader | None:
    """The vision LLM for second opinions, or None when LLM_MODEL is empty.

    A missing API key or an unknown provider stops the worker at start-up with Pydantic AI's message
    (which names the variable, never its value), instead of failing on every photo later.
    """
    if settings.llm_model is None:
        log.info("second opinion: off (LLM_MODEL is empty)")
        return None
    log.info("second opinion: %s", settings.llm_model)
    pydantic_ai.BANNER_ENABLED = False  # the worker's log is ours: no first-run banner between its lines
    return PydanticAiVisionReader(settings.llm_model, timeout_seconds=settings.llm_timeout_seconds)


def build_reading_worker(settings: Settings, *, ocr: OcrReader) -> ReadNextPhoto:
    """Wire one turn of the reading worker: queue -> read the photo -> save the readings."""
    engine = create_database_engine(settings.database_url)
    orders = SqlOrderRepository(engine)
    photos = LocalPhotoStorage(settings.photo_dir, max_bytes=settings.photo_max_bytes, max_side=settings.photo_max_side)
    return ReadNextPhoto(
        SqlReadingQueue(engine, lease=timedelta(minutes=settings.reading_lease_minutes)),
        ReadPhoto(orders, photos, ocr, vision=build_vision(settings), threshold=settings.ocr_confidence_threshold),
        FailPhotoReading(orders),
        max_attempts=settings.reading_max_attempts,
    )


def create() -> FastAPI:
    """Application factory for uvicorn (--factory): settings are read when the server starts."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env(os.environ)
    panel_labels = build_ocr(settings)
    # The server stays up, so the models are loaded once at start rather than on the first panel label photo,
    # where the person would wait for them. In the background: the API answers meanwhile, and a panel label
    # sent before they are ready waits for them.
    threading.Thread(target=_load_models, args=(panel_labels,), name="ocr-warm-up", daemon=True).start()
    return create_app(build_services(settings, panel_labels))


def _load_models(reader: PaddleOcrReader) -> None:
    log.info("loading OCR models for panel labels")
    try:
        reader.warm_up(single_lines=True)
    except Exception:  # the API still serves everything else; reading a panel label will show the error
        log.exception("OCR models for panel labels could not be loaded")
        return
    log.info("OCR models for panel labels ready")
