"""The reading worker's loop, without a database or OCR."""

import logging
import threading
from uuid import uuid4

from app.core.ports.reading_queue import ReadingJob
from app.core.use_cases.read_next_photo import ReadingOutcome, ReadingResult
from app.worker import run

JOB = ReadingJob("1234567890", uuid4(), uuid4(), 1)


def steps(*results):
    """A step function returning the given results in turn, then setting `stop`."""
    stop = threading.Event()
    remaining = list(results)

    def step():
        if not remaining:
            stop.set()
            return None
        result = remaining.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return step, stop


def test_the_loop_keeps_reading_until_stopped(caplog):
    read = ReadingOutcome(JOB, ReadingResult.READ, 12.34)
    step, stop = steps(read, None, read)

    with caplog.at_level(logging.INFO, logger="app.worker"):
        run(step, stop, idle_seconds=0.01)

    assert [r.getMessage() for r in caplog.records].count(f"read photo {str(JOB.photo_id)[:8]} of order 1234567890, attempt 1 in 12.3 s") == 2


def test_an_unexpected_error_does_not_stop_the_worker(caplog):
    read = ReadingOutcome(JOB, ReadingResult.READ, 1.0)
    step, stop = steps(ConnectionError("database restarting"), read)

    with caplog.at_level(logging.INFO, logger="app.worker"):
        run(step, stop, idle_seconds=0.01)

    messages = [r.getMessage() for r in caplog.records]
    assert any("reading turn failed" in m for m in messages)
    assert any(m.startswith("read photo") for m in messages)  # the next turn still ran


def test_a_stop_while_idle_ends_the_loop_at_once():
    stop = threading.Event()
    stop.set()
    run(lambda: None, stop, idle_seconds=60)  # returns immediately instead of waiting a minute
