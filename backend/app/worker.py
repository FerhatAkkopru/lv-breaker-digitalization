"""The reading worker: a separate process that reads queued photos one at a time.

Uploading only stores photos and queues them; this process does the slow part (OCR, later the LLM),
so the API stays fast for everybody. Each worker loads its own OCR models (about 0.5 GB), so the
number of workers is chosen by the CPU cores and memory of the machine.

Run locally (database running, migrations applied):
    uv run --env-file ../.env python -m app.worker
In Docker this is the `worker` service; more workers: docker compose up -d --scale worker=2

SIGTERM or Ctrl+C stops it cleanly: the photo being read is finished first. If the process is
killed in the middle anyway, the job's lease runs out and another worker takes the photo again.
"""

import logging
import os
import signal
import threading
from collections.abc import Callable

from app.core.use_cases.read_next_photo import ReadingOutcome, ReadingResult
from app.main import build_ocr, build_reading_worker
from app.settings import Settings

log = logging.getLogger("app.worker")


def run(step: Callable[[], ReadingOutcome | None], stop: threading.Event, idle_seconds: float) -> None:
    """Take turns until `stop` is set; wait `idle_seconds` when the queue is empty."""
    while not stop.is_set():
        try:
            outcome = step()
        except Exception:  # noqa: BLE001 - e.g. the database is restarting; the loop must survive it
            log.exception("reading turn failed; trying again shortly")
            stop.wait(idle_seconds)
            continue
        if outcome is None:
            stop.wait(idle_seconds)
        else:
            report(outcome)


def report(outcome: ReadingOutcome) -> None:
    job = outcome.job
    where = f"photo {str(job.photo_id)[:8]} of order {job.order_no}, attempt {job.attempt}"
    if outcome.result is ReadingResult.READ:
        log.info("read %s in %.1f s", where, outcome.seconds)
    elif outcome.result is ReadingResult.SKIPPED:
        log.info("skipped %s: %s", where, outcome.error or "nothing left to read")
    elif outcome.result is ReadingResult.RETRY:
        log.warning("could not read %s after %.1f s, will try again: %s", where, outcome.seconds, outcome.error)
    else:
        log.error("gave up on %s after %.1f s: %s", where, outcome.seconds, outcome.error)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env(os.environ)

    log.info("loading OCR models")
    ocr = build_ocr(settings)
    ocr.warm_up()  # also reads a test image: a broken OCR stops the worker here, not on a real photo
    worker = build_reading_worker(settings, ocr=ocr)

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    log.info("reading worker ready")
    run(worker.execute, stop, settings.reading_idle_seconds)
    log.info("reading worker stopped")


if __name__ == "__main__":
    main()
