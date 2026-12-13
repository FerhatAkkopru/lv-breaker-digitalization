"""Reading orders for the screens. Nothing here changes an order."""

from uuid import UUID

from app.core.domain.device_types import searchable_fields
from app.core.domain.entities import Order
from app.core.domain.history import HistoryEntry
from app.core.ports.order_repository import DeviceMatch, OrderRepository, OrderSummary
from app.core.use_cases.common import get_order


class ListOrders:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self) -> list[OrderSummary]:
        return self._orders.list_summaries()


class GetOrder:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str) -> Order:
        return get_order(self._orders, order_no)  # raises OrderNotFound


class SearchDevices:
    """Finds devices in every order by the fields their types mark as searchable (ID number, MLFB, serial
    number, yellow label), e.g. "which panel holds OE/...012?". Only current values are searched: a reading
    nobody kept does not count."""

    FIELDS = searchable_fields()
    MIN_LENGTH = 3  # shorter text matches nearly everything
    LIMIT = 20

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, text: str) -> list[DeviceMatch]:
        text = text.strip()
        if len(text) < self.MIN_LENGTH:
            return []
        return self._orders.find_devices(text[:100], self.FIELDS, self.LIMIT)


class GetHistory:
    """Who did what in an order, newest first; only one device's entries when a device is given."""

    LIMIT = 200

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, device_id: UUID | None = None) -> list[HistoryEntry]:
        get_order(self._orders, order_no)  # OrderNotFound for an unknown order
        return self._orders.history(order_no, device_id, self.LIMIT)
