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
