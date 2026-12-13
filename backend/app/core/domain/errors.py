"""Errors raised when a business rule is broken."""

from datetime import UTC, datetime


class DomainError(Exception):
    """Base class for every business rule violation."""


class InvalidFieldValue(DomainError):
    def __init__(self, field: str, value: str):
        super().__init__(f"{value!r} does not match the expected format of {field}")
        self.field = field
        self.value = value


class MissingRequiredValue(DomainError):
    def __init__(self, field: str):
        super().__init__(f"{field} is required and cannot be empty")
        self.field = field


class InvalidOrderNumber(DomainError):
    def __init__(self, value: str):
        super().__init__(f"{value!r} is not a valid order number")
        self.value = value


class InvalidPanelNumber(DomainError):
    def __init__(self, value: int):
        super().__init__(f"panel number must be 1 or higher, got {value}")
        self.value = value


class DuplicatePanel(DomainError):
    def __init__(self, number: int):
        super().__init__(f"panel {number} already exists in this order")
        self.number = number


class PanelNotFound(DomainError):
    def __init__(self, number: int):
        super().__init__(f"panel {number} does not exist in this order")
        self.number = number


class PanelMarkedEmpty(DomainError):
    def __init__(self, number: int):
        super().__init__(f"panel {number} is marked as having no devices")
        self.number = number


class PanelHasDevices(DomainError):
    def __init__(self, number: int):
        super().__init__(f"panel {number} has devices and cannot be marked as empty")
        self.number = number


class DeviceNotReviewed(DomainError):
    def __init__(self, fields: list[str]):
        super().__init__(f"these fields still need review: {', '.join(fields)}")
        self.fields = fields


class DeviceAlreadyApproved(DomainError):
    def __init__(self):
        super().__init__("the device is approved; reopen it before changing it")


class UnknownField(DomainError):
    def __init__(self, field: str):
        super().__init__(f"this device has no field named {field!r}")
        self.field = field


class FieldNotConfirmed(DomainError):
    def __init__(self, field: str):
        super().__init__(f"{field} has no decision by a person to take back")
        self.field = field


class OrderHasApprovedDevices(DomainError):
    """An order is deleted only without approved work in it: someone checked those breakers."""

    def __init__(self, count: int):
        super().__init__(
            f"{count} breaker{'' if count == 1 else 's'} of this order {'is' if count == 1 else 'are'} approved; "
            "reopen them before deleting the order"
        )
        self.count = count


class OrderNotFound(DomainError):
    def __init__(self, order_no: str):
        super().__init__(f"order {order_no} does not exist")
        self.order_no = order_no


class OrderAlreadyExists(DomainError):
    def __init__(self, order_no: str):
        super().__init__(f"order {order_no} already exists")
        self.order_no = order_no


class DeviceNotFound(DomainError):
    def __init__(self, device_id: object):
        super().__init__(f"device {device_id} does not exist in this order")
        self.device_id = device_id


class ConcurrentModification(DomainError):
    def __init__(self, order_no: str, changed_by: str | None = None, changed_at: datetime | None = None):
        who = f" by {changed_by}" if changed_by else " by someone else"
        when = f" at {changed_at.astimezone(UTC):%H:%M} UTC" if changed_at else ""  # the screen shows local time
        super().__init__(f"order {order_no} was changed{who}{when}; reload it and try again")
        self.order_no = order_no
        self.changed_by = changed_by
        self.changed_at = changed_at


class InvalidPhoto(DomainError):
    """The uploaded file is not an image the system accepts (wrong type, broken, too large)."""

    def __init__(self, reason: str):
        super().__init__(f"the photo was rejected: {reason}")
        self.reason = reason


class PhotoNotFound(DomainError):
    def __init__(self, stored_name: str):
        super().__init__(f"no stored photo named {stored_name!r}")
        self.stored_name = stored_name


class UnknownPhoto(DomainError):
    def __init__(self, photo_id: object):
        super().__init__(f"photo {photo_id} does not belong to this device")
        self.photo_id = photo_id


class PhotoNotPending(DomainError):
    """The reading worker got a photo that is no longer waiting to be read."""

    def __init__(self, photo_id: object):
        super().__init__(f"photo {photo_id} is not waiting to be read")
        self.photo_id = photo_id


class PhotoNotFailed(DomainError):
    def __init__(self, photo_id: object):
        super().__init__(f"photo {photo_id} was not refused by the reader, so there is nothing to retry")
        self.photo_id = photo_id


class PhotoBeingRead(DomainError):
    """A photo the reading worker may be reading right now cannot be removed; its readings would come back."""

    def __init__(self, photo_id: object):
        super().__init__(f"photo {photo_id} is still being read; remove it after that")
        self.photo_id = photo_id


class DeviceBusy(DomainError):
    """The reading worker may be writing to this device: its photos are being read or the LLM is asked."""

    def __init__(self, device_id: object):
        super().__init__("the device's photos are still being read; remove it after that")
        self.device_id = device_id


class PhotosStillBeingRead(DomainError):
    def __init__(self, count: int):
        super().__init__(f"{count} photo(s) of this device are still being read; approve it after that")
        self.count = count


class UnknownReportFormat(DomainError):
    def __init__(self, requested: str, available: list[str]):
        super().__init__(f"no report as {requested!r}; available: {', '.join(available)}")
        self.requested = requested
        self.available = available


class NotAuthenticated(DomainError):
    def __init__(self, reason: str = "sign in first"):
        super().__init__(reason)
        self.reason = reason
