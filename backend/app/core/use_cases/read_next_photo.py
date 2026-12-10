"""One turn of the reading worker: take the next waiting photo from the queue and read it.

What a failure means is decided here, so the worker process itself stays a plain loop:
- the order, device or photo no longer exists: nothing left to do, the job is dropped;
- the stored file is missing or cannot be decoded: trying again cannot help, the photo is marked failed;
- anything else (OCR crashed, the database was briefly unreachable): the photo goes back to the end
  of the queue, and is marked failed after max_attempts, so one broken photo never blocks the queue.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from app.core.domain.errors import DeviceNotFound, InvalidPhoto, OrderNotFound, PhotoNotFound, UnknownPhoto
from app.core.ports.reading_queue import ReadingJob, ReadingQueue
from app.core.use_cases.read_photo import FailPhotoReading, ReadPhoto

GONE = (OrderNotFound, DeviceNotFound, UnknownPhoto)  # the record the job points to was removed
HOPELESS = (PhotoNotFound, InvalidPhoto)  # the stored file is missing or cannot be decoded


class ReadingResult(StrEnum):
    READ = "read"
    SKIPPED = "skipped"  # nothing to do: already read, or no longer there
    RETRY = "retry"  # this try failed, the photo is queued again
    FAILED = "failed"  # given up; the person sees why and can try again


@dataclass(frozen=True)
class ReadingOutcome:
    job: ReadingJob
    result: ReadingResult
    seconds: float
    error: str | None = None


def describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


class ReadNextPhoto:
    def __init__(
        self,
        queue: ReadingQueue,
        read: ReadPhoto,
        fail: FailPhotoReading,
        max_attempts: int = 3,
        clock: Callable[[], float] = time.perf_counter,
    ):
        self._queue = queue
        self._read = read
        self._fail = fail
        self._max_attempts = max_attempts
        self._clock = clock

    def execute(self) -> ReadingOutcome | None:
        """Read the next waiting photo; None when the queue is empty."""
        job = self._queue.claim_next()
        if job is None:
            return None
        started = self._clock()
        result, error = self._handle(job)
        return ReadingOutcome(job, result, self._clock() - started, error)

    def _handle(self, job: ReadingJob) -> tuple[ReadingResult, str | None]:
        try:
            read = self._read.execute(job.order_no, job.device_id, job.photo_id)
        except GONE as error:
            self._queue.finish(job)
            return ReadingResult.SKIPPED, describe(error)
        except HOPELESS as error:
            return self._give_up(job, describe(error))
        except Exception as error:  # noqa: BLE001 - any other failure gets another try
            if job.attempt >= self._max_attempts:
                return self._give_up(job, describe(error))
            self._queue.release(job, describe(error))
            return ReadingResult.RETRY, describe(error)

        self._queue.finish(job)
        return (ReadingResult.READ if read else ReadingResult.SKIPPED), None

    def _give_up(self, job: ReadingJob, error: str) -> tuple[ReadingResult, str]:
        try:
            self._fail.execute(job.order_no, job.device_id, job.photo_id, error)
        except GONE:
            pass  # removed meanwhile: nobody is waiting for this photo any more
        self._queue.finish(job)
        return ReadingResult.FAILED, error
