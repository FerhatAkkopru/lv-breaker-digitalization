"""Everything the API needs, built once by the composition root (app/main.py) and handed to the app.

The API only knows use cases and ports; which adapters stand behind them is decided in main.py.
Tests build the same object with in-memory fakes.
"""

from dataclasses import dataclass

from app.core.ports.authenticator import Authenticator
from app.core.ports.photo_storage import PhotoStorage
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
from app.core.use_cases.review_device import ApproveDevice, ConfirmField, ReopenDevice, UndoFieldConfirmation
from app.core.use_cases.second_opinion import AskSecondOpinion
from app.core.use_cases.view_orders import GetHistory, GetOrder, ListOrders, SearchDevices


@dataclass(frozen=True)
class Services:
    authenticator: Authenticator
    photos: PhotoStorage
    list_orders: ListOrders
    get_order: GetOrder
    search_devices: SearchDevices
    get_history: GetHistory
    create_order: CreateOrder
    edit_order: EditOrder
    delete_order: DeleteOrder
    add_panel: AddPanel
    mark_panel_empty: MarkPanelEmpty
    add_device: AddDevice
    remove_panel: RemovePanel
    remove_device: RemoveDevice
    add_device_photos: AddDevicePhotos
    retry_photo_reading: RetryPhotoReading
    remove_photo: RemovePhoto
    confirm_field: ConfirmField
    undo_field_confirmation: UndoFieldConfirmation
    approve_device: ApproveDevice
    reopen_device: ReopenDevice
    make_report: MakeReport
    ask_second_opinion: AskSecondOpinion | None = None  # None: no LLM configured (LLM_MODEL is empty)
    read_panel_label: ReadPanelLabel | None = None  # None: no OCR in this API (tests); the route answers 503
    photos_per_upload: int = 5
    photo_max_bytes: int = 40 * 1024 * 1024
