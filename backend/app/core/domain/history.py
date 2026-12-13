"""The history of an order: who did what, and when. Kept for quality control ("who approved this?").

An entry is written in the same save as the change it describes, so the history and the order can never
disagree. Entries are never changed or deleted, also not when the panel or device they name is removed.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class Action(StrEnum):
    ORDER_CREATED = "order_created"
    ORDER_EDITED = "order_edited"
    PANEL_ADDED = "panel_added"
    PANEL_MARKED_EMPTY = "panel_marked_empty"
    PANEL_REMOVED = "panel_removed"
    DEVICE_ADDED = "device_added"
    DEVICE_REMOVED = "device_removed"
    PHOTOS_UPLOADED = "photos_uploaded"
    PHOTO_READ = "photo_read"
    PHOTO_FAILED = "photo_failed"
    PHOTO_RETRIED = "photo_retried"
    PHOTO_REMOVED = "photo_removed"
    SECOND_OPINION = "second_opinion"
    FIELD_CONFIRMED = "field_confirmed"
    FIELD_UNDONE = "field_undone"
    DEVICE_APPROVED = "device_approved"
    DEVICE_REOPENED = "device_reopened"
    REPORT_DOWNLOADED = "report_downloaded"


MAX_DETAIL_LENGTH = 300


@dataclass(frozen=True)
class HistoryEntry:
    user: str
    action: Action
    panel_number: int | None = None
    device_id: UUID | None = None  # kept after the device is removed, so its entries can still be found
    detail: str | None = None  # e.g. "ID number: OE/123456789012", "photo 2", "pdf, draft"
    at: datetime | None = None  # set by the repository when the entry is saved

    def __post_init__(self) -> None:
        if self.detail is not None and len(self.detail) > MAX_DETAIL_LENGTH:
            object.__setattr__(self, "detail", self.detail[: MAX_DETAIL_LENGTH - 1] + "…")
