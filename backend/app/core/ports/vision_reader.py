"""Port: a vision LLM that gives a second opinion on a single field."""

from typing import Protocol

from app.core.domain.device_types import FieldSpec


class VisionUnavailable(Exception):
    """The LLM could not be asked (busy, unreachable, too slow, no usable answer).

    Different from an answer of None ("I cannot read it"): this one is shown to the person, who can
    ask again later. `reason` is a short sentence for the screen, never the technical error.
    """

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class VisionReader(Protocol):
    def read_field(self, image: bytes, field: FieldSpec) -> str | None:
        """Read one field from the crop of the region OCR read it from.

        Return None if the value cannot be read; raise VisionUnavailable if the LLM could not be asked.
        The answer is untrusted input: it goes through the same format rules as any OCR reading.
        """
        ...
