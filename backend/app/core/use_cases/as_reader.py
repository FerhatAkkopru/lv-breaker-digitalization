"""Saving as the reading worker: the shared rules of the use cases that change an order on its behalf."""

from collections.abc import Callable

from app.core.domain.entities import Order
from app.core.domain.errors import ConcurrentModification
from app.core.ports.order_repository import OrderRepository
from app.core.use_cases.common import get_order

READER = "OCR"  # recorded as the author of the changes the reading worker makes
SAVE_ATTEMPTS = 3
MAX_ERROR_LENGTH = 200


def change_as_reader(
    orders: OrderRepository, order_no: str, change: Callable[[Order], bool], attempts: int = SAVE_ATTEMPTS
) -> bool:
    """Apply `change` to the current version of the order and save it as READER.

    `change` returns False when there is nothing (left) to do. If someone saved the order in between,
    the order is loaded again and the change applied once more, so nobody's change is overwritten.
    """
    for attempt in range(1, attempts + 1):
        order = get_order(orders, order_no)
        if not change(order):
            return False
        order.record_change(READER)
        try:
            orders.save(order)
            return True
        except ConcurrentModification:
            if attempt == attempts:
                raise
    return False  # not reached; keeps type checkers happy
