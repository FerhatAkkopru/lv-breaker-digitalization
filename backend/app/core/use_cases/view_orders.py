"""Reading orders for the screens. Nothing here changes an order."""

from app.core.domain.entities import Order
from app.core.ports.order_repository import OrderRepository, OrderSummary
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
