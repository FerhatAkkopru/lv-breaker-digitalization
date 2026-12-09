"""Port: saves and loads orders with their panels and devices."""

from typing import Protocol

from app.core.domain.entities import Order


class OrderRepository(Protocol):
    def get(self, order_no: str) -> Order | None: ...

    def save(self, order: Order) -> None:
        """Insert the order or update it, together with its panels and devices.

        Raises ConcurrentModification if the order was saved by someone else after it was loaded
        (its version no longer matches). On success, order.version is increased.
        """
        ...
