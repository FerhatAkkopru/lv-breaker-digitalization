"""Reading orders for the screens. Nothing here changes an order."""

from uuid import UUID

from app.core.domain.device_types import searchable_fields
from app.core.domain.entities import Order
from app.core.domain.history import HistoryEntry
from app.core.ports.order_repository import DeviceMatch, DeviceQuery, OrderRepository, OrderSummary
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
    """Finds devices in every order (brief 4.5): by text in the fields their types mark as searchable (ID
    number, MLFB, serial number, yellow label) in every order, e.g. "which panel holds OE/...012?", and down
    the order's hierarchy (brief 4.4): an order, one of its panels, a device type, e.g. "the current
    transformers in panel 3 of order 7024...". Only current values are searched: a reading nobody kept does
    not count."""

    FIELDS = searchable_fields()
    MIN_LENGTH = 3  # shorter text matches nearly everything
    LIMIT = 200  # every device of a large order

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self, text: str = "", *, order_no: str = "", panel_number: int | None = None, device_type: str | None = None
    ) -> list[DeviceMatch]:
        query = DeviceQuery(text.strip()[:100], order_no.strip()[:20], panel_number, device_type or None)
        if query.is_empty or 0 < len(query.text) < self.MIN_LENGTH:
            return []
        return self._orders.find_devices(query, self.FIELDS, self.LIMIT)


class GetHistory:
    """Who did what in an order, newest first; only one device's entries when a device is given."""

    LIMIT = 200

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, device_id: UUID | None = None) -> list[HistoryEntry]:
        get_order(self._orders, order_no)  # OrderNotFound for an unknown order
        return self._orders.history(order_no, device_id, self.LIMIT)
