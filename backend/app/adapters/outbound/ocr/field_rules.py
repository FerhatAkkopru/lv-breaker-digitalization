"""Which reading rules belong to which device type.

For each type: how its fields are found among the OCR lines of one photo, and how a value given as plain text
(the vision LLM's answer) is fitted to its format with the same character fixes. A new device type adds its
own rules module and one line in each table; a type without rules is read by nobody and goes to a person.
"""

from collections.abc import Callable

from app.adapters.outbound.ocr import breaker_fields, transformer_fields
from app.adapters.outbound.ocr.label_text import Extraction, Line
from app.core.domain.device_types import DeviceType

Extractor = Callable[[list[Line]], dict[str, Extraction | None]]
Fitter = Callable[[str, str], str | None]

EXTRACTORS: dict[DeviceType, Extractor] = {
    DeviceType.CIRCUIT_BREAKER: breaker_fields.extract_all,
    DeviceType.CURRENT_TRANSFORMER: transformer_fields.extract_current_transformer,
    DeviceType.VOLTAGE_TRANSFORMER: transformer_fields.extract_voltage_transformer,
}

FITTERS: dict[DeviceType, Fitter] = {
    DeviceType.CIRCUIT_BREAKER: breaker_fields.fit_answer,
    DeviceType.CURRENT_TRANSFORMER: transformer_fields.fit_answer,
    DeviceType.VOLTAGE_TRANSFORMER: transformer_fields.fit_answer,
}


def has_rules(device_type: DeviceType) -> bool:
    return device_type in EXTRACTORS


def extract(device_type: DeviceType, lines: list[Line]) -> dict[str, Extraction | None]:
    """Every field of the type found on these lines (None where it was not found); {} for a type without rules."""
    rule = EXTRACTORS.get(device_type)
    return rule(lines) if rule else {}


def fit_answer(device_type: DeviceType | None, name: str, text: str) -> str | None:
    """The text fitted to the field's format, or None when it cannot be (or the type has no rules)."""
    fit = FITTERS.get(device_type) if device_type else None
    return fit(name, text) if fit else None
