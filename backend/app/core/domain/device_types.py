"""Which fields each device type has and how each field is validated.

Adding a new device type (e.g. a current transformer) means adding a new
DeviceTypeSpec here, not changing the code that uses it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from app.core.domain import formats


class DeviceType(StrEnum):
    CIRCUIT_BREAKER = "circuit_breaker"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    validate: Callable[[str], bool]
    required: bool = True


@dataclass(frozen=True)
class DeviceTypeSpec:
    type: DeviceType
    fields: tuple[FieldSpec, ...]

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
    fields=(
        FieldSpec("mlfb", "MLFB", formats.is_valid_mlfb),
        FieldSpec("mlfb_options", "MLFB options (Z=)", formats.is_valid_mlfb_options, required=False),
        FieldSpec("id_no", "ID number", formats.is_valid_id_number),
        FieldSpec("in_rating", "Rated current (In)", formats.is_valid_in_rating),
        FieldSpec("yellow_label", "Yellow label", formats.is_valid_yellow_label),
    ),
)

DEVICE_TYPES: dict[DeviceType, DeviceTypeSpec] = {
    CIRCUIT_BREAKER.type: CIRCUIT_BREAKER,
}
