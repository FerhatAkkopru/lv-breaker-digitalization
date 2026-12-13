"""Order -> Panel -> Device: the records the system keeps.

The key rule lives in Device.approve(): a device can only be approved by a person,
and only when none of its fields needs review. Until then it stays a draft and never
reaches the report, so a low-confidence reading cannot be saved as final by itself.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from app.core.domain import formats
from app.core.domain.device_types import DEVICE_TYPES, DeviceType, DeviceTypeSpec
from app.core.domain.errors import (
    DeviceAlreadyApproved,
    DeviceBusy,
    DeviceNotFound,
    DeviceNotReviewed,
    DuplicatePanel,
    InvalidOrderNumber,
    InvalidPanelNumber,
    OrderHasApprovedDevices,
    PanelHasDevices,
    PanelMarkedEmpty,
    PanelNotFound,
    PhotoNotFailed,
    PhotoBeingRead,
    PhotoNotPending,
    PhotosStillBeingRead,
    UnknownField,
    UnknownPhoto,
)
from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD, Field, FieldStatus, Reading
from app.core.domain.history import Action, HistoryEntry


class DeviceStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class PhotoStatus(StrEnum):
    PENDING = "pending"  # stored, waiting for the reading worker
    READ = "read"  # OCR (and, if needed, the LLM) has read it
    FAILED = "failed"  # the reader gave up; the user can try again


@dataclass
class Photo:
    id: UUID
    stored_name: str  # random name given by the storage, never the uploaded file name
    # Photos stored before reading moved to the queue were read during the upload, so READ is the default.
    status: PhotoStatus = PhotoStatus.READ
    error: str | None = None  # why reading failed, shown to the user


@dataclass
class Device:
    device_type: DeviceType
    id: UUID = field(default_factory=uuid4)
    photos: list[Photo] = field(default_factory=list)
    fields: dict[str, Field] = field(default_factory=dict)
    status: DeviceStatus = DeviceStatus.DRAFT
    approved_by: str | None = None
    # Why the last second opinion could not be had ("the LLM cannot be reached"), shown to the person;
    # None when it was had or never needed.
    second_opinion_error: str | None = None
    # The LLM is being asked right now (set with the last photo's readings, cleared with the answers),
    # so the screen keeps looking for them.
    second_opinion_pending: bool = False

    def __post_init__(self) -> None:
        if not self.fields:
            self.fields = {spec.name: Field(spec) for spec in self.spec.fields}

    @property
    def spec(self) -> DeviceTypeSpec:
        return DEVICE_TYPES[self.device_type]

    @property
    def is_approved(self) -> bool:
        return self.status is DeviceStatus.APPROVED

    @property
    def fields_needing_review(self) -> list[str]:
        return [name for name, f in self.fields.items() if f.status is FieldStatus.NEEDS_REVIEW]

    @property
    def photos_being_read(self) -> list[Photo]:
        return [photo for photo in self.photos if photo.status is PhotoStatus.PENDING]

    def photo(self, photo_id: UUID) -> Photo:
        for photo in self.photos:
            if photo.id == photo_id:
                return photo
        raise UnknownPhoto(photo_id)

    def add_photo(self, photo: Photo) -> None:
        self._ensure_draft()
        self.photos.append(photo)

    def finish_reading(self, photo_id: UUID) -> None:
        """The reader is done with this photo; its readings were added with add_reading()."""
        self._pending(photo_id).status = PhotoStatus.READ

    def fail_reading(self, photo_id: UUID, error: str) -> None:
        photo = self._pending(photo_id)
        photo.status = PhotoStatus.FAILED
        photo.error = error

    def retry_reading(self, photo_id: UUID) -> None:
        """A person asks for a photo the reader gave up on to be read again."""
        self._ensure_draft()
        photo = self.photo(photo_id)
        if photo.status is not PhotoStatus.FAILED:
            raise PhotoNotFailed(photo_id)
        photo.status = PhotoStatus.PENDING
        photo.error = None

    def remove_photo(self, photo_id: UUID, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> Photo:
        """Take a photo away, e.g. one of another device or a blurred one, with everything read from it.

        Every field forgets that photo's OCR and LLM readings and is decided again from the rest. Values a
        person confirmed stay, except one taken from that photo alone (see Field.drop_readings_from). A
        photo still waiting to be read is refused: the worker may be reading it.
        Returns the removed photo, so its file can be deleted too.
        """
        self._ensure_draft()
        photo = self.photo(photo_id)
        if photo.status is PhotoStatus.PENDING:
            raise PhotoBeingRead(photo_id)
        self.photos.remove(photo)
        for f in self.fields.values():
            f.drop_readings_from(photo_id, threshold=threshold)
        if not self.photos:
            self.second_opinion_error = None  # nothing left to ask about
        return photo

    def add_reading(
        self, field_name: str, reading: Reading, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
    ) -> None:
        self._ensure_draft()
        self._field(field_name).add_reading(reading, threshold=threshold)

    def confirm_field(
        self, field_name: str, value: str | None, user: str, *, accept_invalid_format: bool = False
    ) -> None:
        self._ensure_draft()
        self._field(field_name).confirm(value, user, accept_invalid_format=accept_invalid_format)

    def undo_field_confirmation(self, field_name: str, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
        self._ensure_draft()
        self._field(field_name).undo_confirmation(threshold=threshold)

    def approve(self, user: str) -> None:
        self._ensure_draft()
        if reading := self.photos_being_read:  # their readings could still change the fields
            raise PhotosStillBeingRead(len(reading))
        if pending := self.fields_needing_review:
            raise DeviceNotReviewed(pending)
        self.status = DeviceStatus.APPROVED
        self.approved_by = user

    def ensure_removable(self) -> None:
        """A device can be taken out of its panel unless a person approved it (reopen it first) or the reading
        worker may still write to it (photos being read, the LLM being asked): its results would be lost."""
        self._ensure_draft()
        if self.photos_being_read or self.second_opinion_pending:
            raise DeviceBusy(self.id)

    def reopen(self) -> None:
        """Back to draft, e.g. to fix a value after approval."""
        self.status = DeviceStatus.DRAFT
        self.approved_by = None

    def _pending(self, photo_id: UUID) -> Photo:
        photo = self.photo(photo_id)
        if photo.status is not PhotoStatus.PENDING:
            raise PhotoNotPending(photo_id)
        return photo

    def _field(self, name: str) -> Field:
        try:
            return self.fields[name]
        except KeyError:
            raise UnknownField(name) from None

    def _ensure_draft(self) -> None:
        if self.is_approved:
            raise DeviceAlreadyApproved()


@dataclass
class Panel:
    number: int
    devices: list[Device] = field(default_factory=list)
    no_devices: bool = False  # set on purpose by a person, so "empty" is not confused with "not checked yet"

    def __post_init__(self) -> None:
        if self.number < 1:
            raise InvalidPanelNumber(self.number)

    @property
    def is_complete(self) -> bool:
        if self.no_devices:
            return True
        return bool(self.devices) and all(d.is_approved for d in self.devices)

    def add_device(self, device: Device) -> None:
        if self.no_devices:
            raise PanelMarkedEmpty(self.number)
        self.devices.append(device)

    def remove_device(self, device_id: UUID) -> Device:
        """Take a device out, e.g. one added by mistake; returns it, so its photo files can be deleted too."""
        for device in self.devices:
            if device.id == device_id:
                device.ensure_removable()
                self.devices.remove(device)
                return device
        raise DeviceNotFound(device_id)

    def mark_no_devices(self) -> None:
        if self.devices:
            raise PanelHasDevices(self.number)
        self.no_devices = True

    def unmark_no_devices(self) -> None:
        self.no_devices = False


@dataclass
class Order:
    order_no: str
    customer: str = ""
    cubicle_type: str = ""
    panels: dict[int, Panel] = field(default_factory=dict)
    version: int = 0  # set by the repository on every save, used to detect two people saving at once
    last_changed_by: str | None = None  # who made the latest change, shown on the screen
    last_changed_at: datetime | None = None  # set by the repository when it saves
    # What happened since the order was loaded; the repository writes it with the order and empties it.
    new_history: list[HistoryEntry] = field(default_factory=list, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not formats.is_valid_order_number(self.order_no):
            raise InvalidOrderNumber(self.order_no)

    def record_change(self, user: str) -> None:
        self.last_changed_by = user

    def record(
        self,
        user: str,
        action: Action,
        *,
        device_id: UUID | None = None,
        panel_number: int | None = None,
        detail: str | None = None,
    ) -> None:
        """Note who changed the order and what they did; saved together with the change."""
        self.last_changed_by = user
        if panel_number is None and device_id is not None:
            panel_number = self.panel_of(device_id)
        self.new_history.append(HistoryEntry(user, action, panel_number, device_id, detail))

    def edit_details(self, customer: str, cubicle_type: str) -> list[str]:
        """Correct the customer or the cubicle type; returns what changed, in words, for the history.

        The order number is the order's identity (in links, the report's file name and the history), so it is
        not edited: an order created with a wrong number is deleted and created again.
        """
        changes = []
        for label, name, value in (("customer", "customer", customer), ("cubicle type", "cubicle_type", cubicle_type)):
            value = value.strip()
            if value != getattr(self, name):
                setattr(self, name, value)
                changes.append(f"{label}: {_short(value) or '(empty)'}")
        return changes

    def ensure_deletable(self) -> list[Device]:
        """An order can be deleted unless a person approved one of its breakers (reopen them first) or the reading
        worker may still write to one; returns its devices, so their photo files can go too."""
        devices = [device for panel in self.panels.values() for device in panel.devices]
        if approved := [device for device in devices if device.is_approved]:
            raise OrderHasApprovedDevices(len(approved))
        for device in devices:
            device.ensure_removable()
        return devices

    def panel_of(self, device_id: UUID) -> int | None:
        for number, panel in self.panels.items():
            if any(device.id == device_id for device in panel.devices):
                return number
        return None

    @property
    def incomplete_panels(self) -> list[int]:
        return sorted(n for n, p in self.panels.items() if not p.is_complete)

    @property
    def is_ready_for_report(self) -> bool:
        return bool(self.panels) and not self.incomplete_panels

    def add_panel(self, number: int) -> Panel:
        if number in self.panels:
            raise DuplicatePanel(number)
        panel = Panel(number)
        self.panels[number] = panel
        return panel

    def remove_panel(self, number: int) -> list[Device]:
        """Take a panel out with its devices, all or nothing; returns the devices, so their photo files can go.

        Refused when any of its devices could not be removed on its own (approved, or still being read).
        """
        panel = self.panel(number)
        for device in panel.devices:
            device.ensure_removable()
        del self.panels[number]
        return panel.devices

    def remove_device(self, device_id: UUID) -> Device:
        for panel in self.panels.values():
            if any(device.id == device_id for device in panel.devices):
                return panel.remove_device(device_id)
        raise DeviceNotFound(device_id)

    def device(self, device_id: UUID) -> Device:
        for panel in self.panels.values():
            for device in panel.devices:
                if device.id == device_id:
                    return device
        raise DeviceNotFound(device_id)

    def panel(self, number: int) -> Panel:
        try:
            return self.panels[number]
        except KeyError:
            raise PanelNotFound(number) from None


def _short(text: str, limit: int = 60) -> str:
    """A value as the history shows it: long ones cut, so a line stays readable (and within its column)."""
    return text if len(text) <= limit else text[: limit - 1] + "…"
