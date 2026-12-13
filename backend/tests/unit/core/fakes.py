"""In-memory stand-ins for the ports, so use cases can be tested without OCR, an LLM or a database."""

import copy
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from app.core.domain.device_types import DeviceType, FieldSpec
from app.core.domain.entities import Order
from app.core.domain.errors import ConcurrentModification, OrderNotFound
from app.core.domain.history import HistoryEntry
from app.core.ports.ocr_reader import DetectedField
from app.core.ports.order_repository import DeviceMatch, DeviceQuery, OrderSummary
from app.core.ports.reading_queue import ReadingJob
from app.core.ports.vision_reader import VisionUnavailable


class InMemoryOrderRepository:
    """Stores copies, so a use case that forgets to call save() fails the tests.

    Follows the same version rule as the real repository.
    """

    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}
        self._history: dict[str, list[HistoryEntry]] = {}
        self.save_count = 0

    def get(self, order_no: str) -> Order | None:
        order = self._orders.get(order_no)
        return copy.deepcopy(order) if order else None

    def list_summaries(self) -> list[OrderSummary]:
        summaries = [
            OrderSummary(
                order_no=o.order_no,
                customer=o.customer,
                cubicle_type=o.cubicle_type,
                panel_count=len(o.panels),
                device_count=sum(len(p.devices) for p in o.panels.values()),
                approved_device_count=sum(d.is_approved for p in o.panels.values() for d in p.devices),
                last_changed_by=o.last_changed_by,
                last_changed_at=o.last_changed_at,
            )
            for o in self._orders.values()
        ]
        return sorted(summaries, key=lambda s: s.last_changed_at or datetime.min.replace(tzinfo=UTC), reverse=True)

    def find_devices(self, query: DeviceQuery, fields: tuple[str, ...], limit: int) -> list[DeviceMatch]:
        matches = []
        newest_first = sorted(
            self._orders.values(), key=lambda o: o.last_changed_at or datetime.min.replace(tzinfo=UTC), reverse=True
        )
        for order in newest_first:
            if query.order_no not in ("", order.order_no):
                continue
            for number in sorted(order.panels):
                if query.panel_number not in (None, number):
                    continue
                panel_devices = order.panels[number].devices
                for position, device in enumerate(panel_devices):
                    if query.device_type not in (None, device.device_type.value):
                        continue
                    values = {name: f.value for name, f in sorted(device.fields.items()) if f.value}
                    text = query.text.upper()
                    hits = [(n, values[n]) for n in sorted(fields) if n in values and text in values[n].upper()]
                    hit = hits[0] if hits else None
                    if query.text and hit is None:
                        continue
                    # the number among the devices of its type in the panel, as on the screen
                    of_type = sum(d.device_type is device.device_type for d in panel_devices[: position + 1])
                    matches.append(
                        DeviceMatch(
                            order.order_no, order.customer, number, of_type, device.id, device.device_type.value,
                            device.is_approved, hit[0] if query.text else None, hit[1] if query.text else None, values,
                        )
                    )
        return matches[:limit]

    def delete(self, order_no: str, version: int) -> None:
        stored = self._orders.get(order_no)
        if stored is None:
            raise OrderNotFound(order_no)
        if stored.version != version:
            raise ConcurrentModification(order_no)
        del self._orders[order_no]
        self._history.pop(order_no, None)

    def save(self, order: Order) -> None:
        stored = self._orders.get(order.order_no)
        if (stored.version if stored else 0) != order.version:
            raise ConcurrentModification(order.order_no)
        order.version += 1
        order.last_changed_at = datetime.now(UTC)
        self.add_history(order.order_no, order.new_history)
        order.new_history.clear()
        self._orders[order.order_no] = copy.deepcopy(order)
        self.save_count += 1

    def history(self, order_no: str, device_id: UUID | None, limit: int) -> list[HistoryEntry]:
        entries = [e for e in reversed(self._history.get(order_no, [])) if device_id is None or e.device_id == device_id]
        return entries[:limit]

    def add_history(self, order_no: str, entries: list[HistoryEntry]) -> None:
        now = datetime.now(UTC)
        self._history.setdefault(order_no, []).extend(replace(entry, at=now) for entry in entries)


class InMemoryPhotoStorage:
    """Stores the data as it is, or through `clean` to imitate what the real storage does to an image."""

    def __init__(self, clean: Callable[[bytes], bytes] = lambda data: data) -> None:
        self.files: dict[str, bytes] = {}
        self._clean = clean

    def save(self, data: bytes, turn: int = 0) -> str:
        name = f"photo-{len(self.files) + 1}.jpg"
        self.files[name] = self.cleaned(data, turn)
        return name

    def cleaned(self, data: bytes, turn: int = 0) -> bytes:
        return self._clean(data) + (f"~{turn}".encode() if turn else b"")  # the turn, to check it

    def load(self, stored_name: str) -> bytes:
        return self.files[stored_name]

    def crop(self, stored_name: str, box, turn: int = 0) -> bytes:
        return f"{stored_name}@{box}".encode() + (f"~{turn}".encode() if turn else b"")  # easy to recognise

    def delete(self, stored_name: str) -> None:
        self.files.pop(stored_name, None)


class FakeOcrReader:
    """Returns the detections prepared for each image."""

    def __init__(self, detections: dict[bytes, list[DetectedField]]) -> None:
        self._detections = detections

    def read(self, image: bytes, device_type: DeviceType) -> list[DetectedField]:
        return self._detections.get(image, [])


class FakeVisionReader:
    """Returns the answers prepared per (image, field name) and records every call."""

    def __init__(
        self, answers: dict[tuple[bytes, str], str | None] | None = None, unavailable: str | None = None
    ) -> None:
        self._answers = answers or {}
        self.unavailable = unavailable  # set: every call fails with this reason, like a model that is down
        self.calls: list[tuple[bytes, str]] = []

    def read_field(self, image: bytes, field: FieldSpec) -> str | None:
        self.calls.append((image, field.name))
        if self.unavailable:
            raise VisionUnavailable(self.unavailable)
        return self._answers.get((image, field.name))


class FakeReadingQueue:
    """Hands out the jobs it was given, in order, and records what happened to each."""

    def __init__(self, jobs: list[ReadingJob] | None = None) -> None:
        self.waiting = list(jobs or [])
        self.finished: list[ReadingJob] = []
        self.released: list[tuple[ReadingJob, str]] = []

    def claim_next(self) -> ReadingJob | None:
        return self.waiting.pop(0) if self.waiting else None

    def finish(self, job: ReadingJob) -> None:
        self.finished.append(job)

    def release(self, job: ReadingJob, error: str) -> None:
        self.released.append((job, error))
