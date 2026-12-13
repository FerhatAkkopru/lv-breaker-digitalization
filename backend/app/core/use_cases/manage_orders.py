"""Setting up an order: the order itself, its panels and the devices in each panel, correcting its details,
and taking a panel, a device or the whole order out again when it was added by mistake."""

import logging
from uuid import UUID

from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order
from app.core.domain.errors import OrderAlreadyExists
from app.core.domain.history import Action
from app.core.ports.order_repository import OrderRepository
from app.core.ports.photo_storage import PhotoStorage
from app.core.use_cases.common import get_order

log = logging.getLogger(__name__)

FROM_LABEL_PHOTO = "number read from a photo of the panel label"  # history detail: the person kept what was read


class CreateOrder:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self,
        order_no: str,
        customer: str = "",
        cubicle_type: str = "",
        *,
        user: str,
        from_label_photo: bool = False,
        first_panel: int | None = None,
        first_panel_from_label_photo: bool = False,
    ) -> Order:
        """first_panel: the panel whose label the order number was read from, added in the same step."""
        if self._orders.get(order_no) is not None:
            raise OrderAlreadyExists(order_no)
        order = Order(order_no, customer, cubicle_type)
        order.record(user, Action.ORDER_CREATED, detail=FROM_LABEL_PHOTO if from_label_photo else None)
        if first_panel is not None:
            order.add_panel(first_panel)
            detail = FROM_LABEL_PHOTO if first_panel_from_label_photo else None
            order.record(user, Action.PANEL_ADDED, panel_number=first_panel, detail=detail)
        self._orders.save(order)
        return order


class EditOrder:
    """A person corrects the customer or the cubicle type; the history says what changed."""

    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self, order_no: str, customer: str, cubicle_type: str, *, user: str, expected_version: int | None = None
    ) -> None:
        order = get_order(self._orders, order_no, expected_version)
        if changes := order.edit_details(customer, cubicle_type):
            order.record(user, Action.ORDER_EDITED, detail="; ".join(changes))
            self._orders.save(order)


class DeleteOrder:
    """A person deletes an order created by mistake, with everything in it.

    Refused while a breaker is approved (someone's checked work: reopen it first) or still being read. The
    order's history goes with it, so the deletion itself is written to the log.
    """

    def __init__(self, orders: OrderRepository, storage: PhotoStorage):
        self._orders = orders
        self._storage = storage

    def execute(self, order_no: str, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        devices = order.ensure_deletable()
        self._orders.delete(order.order_no, order.version)
        photos = sum(len(device.photos) for device in devices)
        log.info(
            "order %s deleted by %s with %d panels, %d devices, %d photos",
            order.order_no, user, len(order.panels), len(devices), photos,
        )
        _delete_photo_files(self._storage, devices)


class AddPanel:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self,
        order_no: str,
        number: int,
        *,
        user: str,
        expected_version: int | None = None,
        from_label_photo: bool = False,
    ) -> None:
        order = get_order(self._orders, order_no, expected_version)
        order.add_panel(number)
        order.record(
            user, Action.PANEL_ADDED, panel_number=number, detail=FROM_LABEL_PHOTO if from_label_photo else None
        )
        self._orders.save(order)


class MarkPanelEmpty:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, number: int, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        order.panel(number).mark_no_devices()
        order.record(user, Action.PANEL_MARKED_EMPTY, panel_number=number)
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
        order.record(user, Action.DEVICE_ADDED, device_id=device.id)
        self._orders.save(order)
        return device.id


class RemoveDevice:
    """A person removes a device with its photos and readings; approved or busy devices are refused."""

    def __init__(self, orders: OrderRepository, storage: PhotoStorage):
        self._orders = orders
        self._storage = storage

    def execute(self, order_no: str, device_id: UUID, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        panel_number = order.panel_of(device_id)
        device = order.remove_device(device_id)
        order.record(
            user, Action.DEVICE_REMOVED, device_id=device_id, panel_number=panel_number, detail=_photos(device.photos)
        )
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
        count = len(devices)
        detail = f"with {count} device{'' if count == 1 else 's'}" if count else None
        order.record(user, Action.PANEL_REMOVED, panel_number=number, detail=detail)
        self._orders.save(order)
        _delete_photo_files(self._storage, devices)


def _photos(photos: list) -> str | None:
    return f"with {len(photos)} photo{'' if len(photos) == 1 else 's'}" if photos else None


def _delete_photo_files(storage: PhotoStorage, devices: list[Device]) -> None:
    """After the save: a failure leaves a file without a record, never a record without its file."""
    for device in devices:
        for photo in device.photos:
            try:
                storage.delete(photo.stored_name)
            except Exception:  # noqa: BLE001 - the removal is saved; only the file stays behind
                log.warning("could not delete the file of photo %s of removed device %s", photo.id, device.id)
