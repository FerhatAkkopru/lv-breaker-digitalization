from app.core.domain.entities import Order
from app.core.domain.errors import ConcurrentModification, OrderNotFound
from app.core.ports.order_repository import OrderRepository


def get_order(orders: OrderRepository, order_no: str, expected_version: int | None = None) -> Order:
    """Load the order; if the caller says which version it saw, refuse when the order has changed since.

    expected_version is the version the person's screen was showing. If someone else saved the
    order after that, deciding on the old screen could approve a value the person never saw.
    None skips the check (used by internal callers and tests that do not show a screen).
    """
    order = orders.get(order_no)
    if order is None:
        raise OrderNotFound(order_no)
    if expected_version is not None and order.version != expected_version:
        raise ConcurrentModification(order_no, order.last_changed_by, order.last_changed_at)
    return order
