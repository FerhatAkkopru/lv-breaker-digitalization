"""Use cases that read orders for the screens. Values are made up."""

import pytest

from app.core.domain.device_types import DeviceType
from app.core.domain.errors import OrderNotFound
from app.core.use_cases.manage_orders import AddDevice, AddPanel, CreateOrder
from app.core.use_cases.review_device import ApproveDevice, ConfirmField
from app.core.use_cases.view_orders import GetOrder, ListOrders
from tests.unit.core.fakes import InMemoryOrderRepository

VALUES = {
    "mlfb": "3WA1234-5AB67-8CD9",
    "mlfb_options": "A12 B34",
    "id_no": "OE/123456789012",
    "in_rating": "1000A",
    "yellow_label": "-QA1 / -ABC01",
}


@pytest.fixture
def orders():
    return InMemoryOrderRepository()


def test_empty_list(orders):
    assert ListOrders(orders).execute() == []


def test_summary_counts_panels_devices_and_approvals(orders):
    CreateOrder(orders).execute("1234567890", customer="Test customer", user="tester")
    AddPanel(orders).execute("1234567890", 1, user="tester")
    AddPanel(orders).execute("1234567890", 2, user="tester")
    approved = AddDevice(orders).execute("1234567890", 1, DeviceType.CIRCUIT_BREAKER, user="tester")
    AddDevice(orders).execute("1234567890", 2, DeviceType.CIRCUIT_BREAKER, user="tester")
    for name, value in VALUES.items():
        ConfirmField(orders).execute("1234567890", approved, name, value, "tester")
    ApproveDevice(orders).execute("1234567890", approved, "ali")

    [summary] = ListOrders(orders).execute()

    assert (summary.panel_count, summary.device_count, summary.approved_device_count) == (2, 2, 1)
    assert summary.customer == "Test customer"
    assert summary.last_changed_by == "ali"


def test_most_recently_changed_order_comes_first(orders):
    CreateOrder(orders).execute("1111111111", user="tester")
    CreateOrder(orders).execute("2222222222", user="tester")
    AddPanel(orders).execute("1111111111", 1, user="tester")

    assert [s.order_no for s in ListOrders(orders).execute()] == ["1111111111", "2222222222"]


def test_get_order_returns_the_whole_order(orders):
    CreateOrder(orders).execute("1234567890", user="tester")
    AddPanel(orders).execute("1234567890", 1, user="tester")
    assert list(GetOrder(orders).execute("1234567890").panels) == [1]


def test_get_unknown_order_raises(orders):
    with pytest.raises(OrderNotFound):
        GetOrder(orders).execute("1234567890")
