"""Port: saves and loads orders with their panels and devices."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.core.domain.entities import Order
from app.core.domain.history import HistoryEntry


@dataclass(frozen=True)
class OrderSummary:
    """One line of the order list: enough to choose an order, without loading its devices."""

    order_no: str
    customer: str
    cubicle_type: str
    panel_count: int
    device_count: int
    approved_device_count: int
    last_changed_by: str | None
    last_changed_at: datetime | None


@dataclass(frozen=True)
class DeviceQuery:
    """Which devices to find, over all orders; every part given must hold."""

    text: str = ""  # contained in one of the searchable fields (any case); "" for any
    order_no: str = ""  # this order only; "" for any (a panel number means something only within its order)
    panel_number: int | None = None
    device_type: str | None = None  # a DeviceType value

    @property
    def is_empty(self) -> bool:
        return not (self.text or self.order_no or self.panel_number is not None or self.device_type)


@dataclass(frozen=True)
class DeviceMatch:
    """A device found by a search, with where it is and what it says."""

    order_no: str
    customer: str
    panel_number: int
    device_number: int  # from 1 among the devices of its type in the panel, as on the screen: "Circuit breaker 2"
    device_id: UUID
    device_type: str
    approved: bool
    field: str | None  # where the text was found: one of the searchable fields, e.g. id_no; None without text
    value: str | None
    values: dict[str, str] = field(default_factory=dict)  # the device's current values, field by field


class OrderRepository(Protocol):
    def get(self, order_no: str) -> Order | None: ...

    def list_summaries(self) -> list[OrderSummary]:
        """All orders, most recently changed first."""
        ...

    def find_devices(self, query: DeviceQuery, fields: tuple[str, ...], limit: int) -> list[DeviceMatch]:
        """Devices in any order that fit the query, the text looked for in these fields; one match per
        device, most recently changed orders first, then by panel and position."""
        ...

    def history(self, order_no: str, device_id: UUID | None, limit: int) -> list[HistoryEntry]:
        """The order's history, newest first; only one device's entries when device_id is given."""
        ...

    def add_history(self, order_no: str, entries: list[HistoryEntry]) -> None:
        """Note something that is not a change of the order itself, e.g. a report download."""
        ...

    def delete(self, order_no: str, version: int) -> None:
        """Delete the order with everything in it: panels, devices, readings, photo records, history.

        Raises ConcurrentModification if the order is no longer at this version (someone changed it after it
        was loaded), and OrderNotFound if it is gone. The photo files are the caller's to delete.
        """
        ...

    def save(self, order: Order) -> None:
        """Insert the order or update it, together with its panels and devices, and write
        order.new_history in the same transaction (then empty it).

        Raises ConcurrentModification if the order was saved by someone else after it was loaded
        (its version no longer matches). On success, order.version is increased and
        order.last_changed_at is set.
        """
        ...
