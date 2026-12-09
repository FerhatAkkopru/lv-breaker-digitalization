"""Errors raised when a business rule is broken."""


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
