"""Reading orders for the screens. Nothing here changes an order."""

from app.core.domain.entities import Order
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
    """Finds devices in every order by their ID number, MLFB or yellow label, e.g. "which panel holds
    OE/...176?". Only current values are searched: a reading nobody kept does not count."""

    FIELDS = ("id_no", "mlfb", "yellow_label")
    MIN_LENGTH = 3  # shorter text matches nearly everything
    LIMIT = 20

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, text: str) -> list[DeviceMatch]:
        text = text.strip()
        if len(text) < self.MIN_LENGTH:
            return []
        return self._orders.find_devices(text[:100], self.FIELDS, self.LIMIT)
