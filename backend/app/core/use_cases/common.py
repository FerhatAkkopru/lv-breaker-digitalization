from app.core.domain.entities import Order
from app.core.domain.errors import OrderNotFound
from app.core.ports.order_repository import OrderRepository


def get_order(orders: OrderRepository, order_no: str) -> Order:
    order = orders.get(order_no)
    if order is None:
        raise OrderNotFound(order_no)
    return order
