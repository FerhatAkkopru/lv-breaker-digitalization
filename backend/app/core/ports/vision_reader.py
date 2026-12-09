"""Port: a vision LLM that gives a second opinion on a single field."""

from typing import Protocol

from app.core.domain.device_types import FieldSpec


class VisionReader(Protocol):
    def read_field(self, image: bytes, field: FieldSpec) -> str | None:
        """Read one field from an image (a crop or the whole photo).

        Return None if the value cannot be read. The answer is untrusted input:
        it goes through the same format rules as any OCR reading.
        """
        ...
