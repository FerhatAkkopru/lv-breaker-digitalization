"""Setting up an order: the order itself, its panels and the devices in each panel."""

from uuid import UUID

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order
from app.core.domain.errors import OrderAlreadyExists
from app.core.ports.order_repository import OrderRepository
from app.core.use_cases.common import get_order


class CreateOrder:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, customer: str = "", cubicle_type: str = "", *, user: str) -> Order:
        if self._orders.get(order_no) is not None:
            raise OrderAlreadyExists(order_no)
        order = Order(order_no, customer, cubicle_type)
        order.record_change(user)
        self._orders.save(order)
        return order


class AddPanel:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, number: int, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        order.add_panel(number)
        order.record_change(user)
        self._orders.save(order)


class MarkPanelEmpty:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, number: int, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        order.panel(number).mark_no_devices()
        order.record_change(user)
        self._orders.save(order)


class AddDevice:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self, order_no: str, panel_no: int, device_type: DeviceType, *, user: str, expected_version: int | None = None
    ) -> UUID:
        order = get_order(self._orders, order_no, expected_version)
        device = Device(device_type)
        order.panel(panel_no).add_device(device)
        order.record_change(user)
        self._orders.save(order)
        return device.id
