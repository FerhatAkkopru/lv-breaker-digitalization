"""A device field, the readings collected for it and the rules that decide its status.

A field never trusts a single source blindly:
- one OCR reading is enough only if it has the right format, high confidence and no character fixes,
- otherwise an LLM reading has to agree with it. Two photos read by the same OCR engine
  do not count as independent: the engine tends to make the same mistake on both,
- an LLM reading alone is never enough,
- the user always has the last word, and once they confirm a value no machine reading changes it.
  They can take a decision back; the field is then decided from its readings again.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from app.core.domain.device_types import FieldSpec
from app.core.domain.errors import FieldNotConfirmed, InvalidFieldValue, MissingRequiredValue

DEFAULT_CONFIDENCE_THRESHOLD = 0.95

Box = tuple[int, int, int, int]  # x1, y1, x2, y2 in pixels on the stored photo


class Source(StrEnum):
    OCR = "ocr"
    LLM = "llm"


class FieldStatus(StrEnum):
    READY = "ready"  # machine readings are trustworthy, waiting for the device approval
    NEEDS_REVIEW = "needs_review"  # missing, conflicting or not trustworthy enough
    CONFIRMED = "confirmed"  # set by a person


@dataclass(frozen=True)
class Reading:
    """One value read by a machine from one photo."""

    value: str
    source: Source
    photo_id: UUID | None = None
    confidence: float | None = None  # LLMs do not give a comparable confidence
    corrected: bool = False  # the OCR adapter had to change characters to fit the format
    box: Box | None = None  # the region of the photo the value was read from; None = the whole photo
    turn: int = 0  # quarter turns clockwise that make the region's text upright


@dataclass
class Field:
    spec: FieldSpec
    readings: list[Reading] = field(default_factory=list)
    value: str | None = None
    status: FieldStatus = FieldStatus.NEEDS_REVIEW
    confirmed_by: str | None = None
    format_override: bool = False  # confirmed although it does not match the format

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def valid_readings(self) -> list[Reading]:
        return [r for r in self.readings if self.spec.validate(r.value)]

    @property
    def has_conflict(self) -> bool:
        """Two or more valid readings with different values, e.g. two photos with different IDs."""
        return len({r.value for r in self.valid_readings}) > 1

    def has_reading_from(self, source: Source) -> bool:
        return any(r.source is source for r in self.readings)

    def add_reading(self, reading: Reading, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
        self.readings.append(reading)
        if self.status is not FieldStatus.CONFIRMED:
            self._decide(threshold)

    def drop_readings_from(self, photo_id: UUID, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
        """Forget what was read from a removed photo, by OCR and by the LLM, and decide again without it.

        A value a person confirmed stays, unless they took it from a reading of that photo that no other
        photo backs up: the photo may have been removed because it shows another breaker, so the decision
        goes back to a person. Without other readings the value stays as a suggestion to check.
        """
        kept = [r for r in self.readings if r.photo_id != photo_id]
        if len(kept) == len(self.readings):
            return
        dropped = {r.value for r in self.readings if r.photo_id == photo_id}
        self.readings = kept
        if self.status is FieldStatus.CONFIRMED:
            if self.value is None or self.value not in dropped or self.value in {r.value for r in kept}:
                return
            self._forget_decision()
            if not kept:
                self.status = FieldStatus.NEEDS_REVIEW  # keeps the value, to check against the label
                return
        if kept:
            self._decide(threshold)
        else:
            self.value = None
            self.status = FieldStatus.NEEDS_REVIEW

    def undo_confirmation(self, *, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
        """Take a person's decision back, e.g. a reading chosen by mistake: the readings decide again."""
        if self.status is not FieldStatus.CONFIRMED:
            raise FieldNotConfirmed(self.name)
        self._forget_decision()
        if self.readings:
            self._decide(threshold)
        else:
            self.value = None
            self.status = FieldStatus.NEEDS_REVIEW

    def _forget_decision(self) -> None:
        self.confirmed_by = None
        self.format_override = False

    def confirm(self, value: str | None, user: str, *, accept_invalid_format: bool = False) -> None:
        value = (value or "").strip() or None
        valid = value is not None and self.spec.validate(value)

        if value is None and self.spec.required:
            raise MissingRequiredValue(self.name)
        if value is not None and not valid and not accept_invalid_format:
            raise InvalidFieldValue(self.name, value)

        self.value = value
        self.status = FieldStatus.CONFIRMED
        self.confirmed_by = user
        self.format_override = value is not None and not valid

    def _decide(self, threshold: float) -> None:
        valid = self.valid_readings
        candidates = valid or self.readings
        # A reading that holds another one whole comes first: "D80 F40 S08" over a cut-off "S08",
        # even if the shorter one was read with a little more confidence.
        best = max(candidates, key=lambda r: (_covers(r.value, candidates), r.confidence or 0.0))
        self.value = best.value

        agreed = len({r.value for r in valid}) == 1
        ocr_and_llm_agree = {r.source for r in valid} == {Source.OCR, Source.LLM}
        strong = any(self._is_strong(r, threshold) for r in valid)

        self.status = FieldStatus.READY if agreed and (ocr_and_llm_agree or strong) else FieldStatus.NEEDS_REVIEW

    @staticmethod
    def _is_strong(reading: Reading, threshold: float) -> bool:
        return (
            reading.source is Source.OCR
            and reading.confidence is not None
            and reading.confidence >= threshold
            and not reading.corrected
        )


def _covers(value: str, readings: list[Reading]) -> int:
    """How many other values this one contains word for word, e.g. "D80 F40 S08" contains "S08"."""
    words = set(value.split())
    return sum(1 for other in {r.value for r in readings} if other != value and set(other.split()) < words)
