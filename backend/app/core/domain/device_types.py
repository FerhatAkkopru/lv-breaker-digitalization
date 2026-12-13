"""Which fields each device type has and how each field is validated.

Adding a new device type (e.g. a current transformer) means adding a new DeviceTypeSpec here, and its reading
rules in the OCR adapter (adapters/outbound/ocr/field_rules.py); the code that uses them stays as it is.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum

from app.core.domain import formats


class DeviceType(StrEnum):
    CIRCUIT_BREAKER = "circuit_breaker"
    CURRENT_TRANSFORMER = "current_transformer"
    VOLTAGE_TRANSFORMER = "voltage_transformer"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    validate: Callable[[str], bool]
    required: bool = True
    # identifies one physical device: different values on different photos mean photos of different devices
    identity: bool = False
    # found by the search across all orders
    searchable: bool = False
    # the type the field belongs to; filled in by DeviceTypeSpec, so the reading rules of that type are used
    device_type: "DeviceType | None" = None


@dataclass(frozen=True)
class DeviceTypeSpec:
    type: DeviceType
    label: str
    fields: tuple[FieldSpec, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "fields", tuple(replace(spec, device_type=self.type) for spec in self.fields))

    def field(self, name: str) -> FieldSpec:
        for spec in self.fields:
            if spec.name == name:
                return spec
        raise KeyError(f"{self.type} has no field named {name!r}")

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(spec.name for spec in self.fields)


CIRCUIT_BREAKER = DeviceTypeSpec(
    type=DeviceType.CIRCUIT_BREAKER,
    label="Circuit breaker",
    fields=(
        FieldSpec("mlfb", "MLFB", formats.is_valid_mlfb, identity=True, searchable=True),
        FieldSpec("mlfb_options", "MLFB options (Z=)", formats.is_valid_mlfb_options, required=False),
        FieldSpec("id_no", "ID number", formats.is_valid_id_number, identity=True, searchable=True),
        FieldSpec("in_rating", "Rated current (In)", formats.is_valid_in_rating),
        FieldSpec("yellow_label", "Yellow label", formats.is_valid_yellow_label, searchable=True),
    ),
)

# What the brief asks to read from a current transformer: ratio, serial number, yellow label.
CURRENT_TRANSFORMER = DeviceTypeSpec(
    type=DeviceType.CURRENT_TRANSFORMER,
    label="Current transformer",
    fields=(
        FieldSpec("ratio", "Ratio", formats.is_valid_ct_ratio),
        FieldSpec("serial_no", "Serial number", formats.is_valid_serial_number, identity=True, searchable=True),
        FieldSpec("yellow_label", "Yellow label", formats.is_valid_designation_label, searchable=True),
    ),
)

# The brief asks only for a voltage transformer's serial number; its yellow label is read too, when it is there.
VOLTAGE_TRANSFORMER = DeviceTypeSpec(
    type=DeviceType.VOLTAGE_TRANSFORMER,
    label="Voltage transformer",
    fields=(
        FieldSpec("serial_no", "Serial number", formats.is_valid_serial_number, identity=True, searchable=True),
        FieldSpec(
            "yellow_label", "Yellow label", formats.is_valid_designation_label, required=False, searchable=True
        ),
    ),
)

DEVICE_TYPES: dict[DeviceType, DeviceTypeSpec] = {
    spec.type: spec for spec in (CIRCUIT_BREAKER, CURRENT_TRANSFORMER, VOLTAGE_TRANSFORMER)
}


def searchable_fields() -> tuple[str, ...]:
    """The fields the search across all orders looks in, over every device type."""
    return tuple(sorted({spec.name for t in DEVICE_TYPES.values() for spec in t.fields if spec.searchable}))
