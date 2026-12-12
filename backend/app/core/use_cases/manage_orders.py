"""Setting up an order: the order itself, its panels and the devices in each panel, and taking a panel or a
device out again when it was added by mistake."""

import logging
from uuid import UUID

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order
from app.core.domain.errors import OrderAlreadyExists
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.use_cases.common import get_order

log = logging.getLogger(__name__)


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


class RemoveDevice:
    """A person removes a device with its photos and readings; approved or busy devices are refused."""

    def __init__(self, orders: OrderRepository, storage: PhotoStorage):
        self._orders = orders
        self._storage = storage

    def execute(self, order_no: str, device_id: UUID, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        device = order.remove_device(device_id)
        order.record_change(user)
        self._orders.save(order)
        _delete_photo_files(self._storage, [device])


class RemovePanel:
    """A person removes a panel with all its devices, their photos and readings; all or nothing."""

    def __init__(self, orders: OrderRepository, storage: PhotoStorage):
        self._orders = orders
        self._storage = storage

    def execute(self, order_no: str, number: int, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        devices = order.remove_panel(number)
        order.record_change(user)
        self._orders.save(order)
        _delete_photo_files(self._storage, devices)


def _delete_photo_files(storage: PhotoStorage, devices: list[Device]) -> None:
    """After the save: a failure leaves a file without a record, never a record without its file."""
    for device in devices:
        for photo in device.photos:
            try:
                storage.delete(photo.stored_name)
            except Exception:  # noqa: BLE001 - the removal is saved; only the file stays behind
                log.warning("could not delete the file of photo %s of removed device %s", photo.id, device.id)
