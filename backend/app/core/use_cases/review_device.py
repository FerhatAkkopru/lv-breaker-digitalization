"""What a person does with a device: confirm or correct fields, approve, reopen."""

from uuid import UUID

from app.core.domain.fields import DEFAULT_CONFIDENCE_THRESHOLD
from app.core.domain.history import Action
from app.core.ports.order_repository import OrderRepository
from app.core.use_cases.common import get_order


class ConfirmField:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(
        self,
        order_no: str,
        device_id: UUID,
        field_name: str,
        value: str | None,
        user: str,
        *,
        accept_invalid_format: bool = False,
        expected_version: int | None = None,
    ) -> None:
        order = get_order(self._orders, order_no, expected_version)
        device = order.device(device_id)
        device.confirm_field(field_name, value, user, accept_invalid_format=accept_invalid_format)
        field = device.fields[field_name]
        detail = f"{field.spec.label}: {field.value or 'not on the label'}"
        if field.format_override:
            detail += " (unexpected format kept)"
        order.record(user, Action.FIELD_CONFIRMED, device_id=device_id, detail=detail)
        self._orders.save(order)


class UndoFieldConfirmation:
    """A person takes back a decision on a field, e.g. a reading chosen by mistake."""

    def __init__(self, orders: OrderRepository, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD):
        self._orders = orders
        self._threshold = threshold

    def execute(
        self, order_no: str, device_id: UUID, field_name: str, *, user: str, expected_version: int | None = None
    ) -> None:
        order = get_order(self._orders, order_no, expected_version)
        device = order.device(device_id)
        device.undo_field_confirmation(field_name, threshold=self._threshold)
        field = device.fields[field_name]
        order.record(user, Action.FIELD_UNDONE, device_id=device_id, detail=field.spec.label)
        self._orders.save(order)


class ApproveDevice:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, device_id: UUID, user: str, *, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        order.device(device_id).approve(user)
        order.record(user, Action.DEVICE_APPROVED, device_id=device_id)
        self._orders.save(order)


class ReopenDevice:
    def __init__(self, orders: OrderRepository):
        self._orders = orders

    def execute(self, order_no: str, device_id: UUID, *, user: str, expected_version: int | None = None) -> None:
        order = get_order(self._orders, order_no, expected_version)
        order.device(device_id).reopen()
        order.record(user, Action.DEVICE_REOPENED, device_id=device_id)
        self._orders.save(order)
