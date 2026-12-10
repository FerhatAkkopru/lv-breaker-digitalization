"""Port: the queue of photos waiting to be read by the reading worker."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class ReadingJob:
    order_no: str
    device_id: UUID
    photo_id: UUID
    attempt: int  # 1 for the first try


class ReadingQueue(Protocol):
    def claim_next(self) -> ReadingJob | None:
        """Take the oldest waiting photo so that no other worker takes it; None if nothing is waiting.

        A photo is waiting when it was uploaded or tried again by a person, or when the worker that took
        it stopped answering for longer than the lease (e.g. it crashed in the middle of OCR).
        """
        ...

    def finish(self, job: ReadingJob) -> None:
        """The photo was read, or given up on: take it off the queue."""
        ...

    def release(self, job: ReadingJob, error: str) -> None:
        """This try failed: put the photo back at the end of the queue for another try."""
        ...
