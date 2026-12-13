"""SqlOrderRepository against PostgreSQL. All values are made up."""

from uuid import uuid4

import pytest

from app.adapters.outbound.persistence.sql_order_repository import SqlOrderRepository
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, Order, Photo
from app.core.domain.errors import ConcurrentModification, OrderNotFound
from app.core.domain.fields import Reading, Source
from app.core.domain.history import Action, HistoryEntry
from app.core.ports.order_repository import DeviceQuery

ORDER_NO = "1234567890"


@pytest.fixture
def repository(engine):
    return SqlOrderRepository(engine)


def full_order() -> Order:
    """Two panels with devices, one empty panel, readings, a confirmed field, a missing second opinion
    and an approved device."""
    order = Order(ORDER_NO, customer="Test customer", cubicle_type="Test type")

    first = Device(DeviceType.CIRCUIT_BREAKER)
    photo = Photo(uuid4(), f"{uuid4()}.jpg")
    first.add_photo(photo)
    first.add_reading("id_no", Reading("OE/123456789012", Source.OCR, photo.id, 0.97, False, (10, 20, 300, 60)))
    first.add_reading("in_rating", Reading("1000A", Source.OCR, photo.id, 0.80, True))
    first.add_reading("in_rating", Reading("1000A", Source.LLM, photo.id))
    first.confirm_field("yellow_label", "-QA1/-AB1", "tester", accept_invalid_format=True)
    first.second_opinion_error = "the LLM is busy, try again later"
    first.second_opinion_pending = True

    second = Device(DeviceType.CIRCUIT_BREAKER)
    for name, value in {
        "mlfb": "3WA1234-5AB67-8CD9",
        "mlfb_options": "A12 B34",
        "id_no": "OE/210987654321",
        "in_rating": "2000A",
        "yellow_label": "-QA1 / -ABC02",
    }.items():
        second.add_reading(name, Reading(value, Source.OCR, None, 0.99))
    second.approve("tester")

    order.add_panel(1).add_device(first)
    order.add_panel(2).add_device(second)
    order.add_panel(3).mark_no_devices()
    return order


def test_unknown_order_returns_none(repository):
    assert repository.get(ORDER_NO) is None


def test_order_is_loaded_exactly_as_it_was_saved(repository):
    order = full_order()
    repository.save(order)
    assert repository.get(ORDER_NO) == order


def test_every_save_increases_the_version(repository):
    order = Order(ORDER_NO)
    repository.save(order)
    assert order.version == 1
    repository.save(order)
    assert order.version == 2
    assert repository.get(ORDER_NO).version == 2


def test_changes_replace_the_previous_state(repository):
    repository.save(full_order())

    order = repository.get(ORDER_NO)
    order.panel(3).unmark_no_devices()
    order.panel(3).add_device(Device(DeviceType.CIRCUIT_BREAKER))
    order.panel(2).devices[0].reopen()
    repository.save(order)

    assert repository.get(ORDER_NO) == order


def test_removed_panels_and_devices_are_gone_after_saving(repository):
    repository.save(full_order())

    order = repository.get(ORDER_NO)
    order.panel(2).devices[0].reopen()
    order.remove_panel(2)
    order.panel(1).add_device(Device(DeviceType.CIRCUIT_BREAKER))
    order.remove_device(order.panel(1).devices[1].id)
    repository.save(order)

    saved = repository.get(ORDER_NO)
    assert sorted(saved.panels) == [1, 3]
    assert len(saved.panel(1).devices) == 1
    assert saved == order


def test_devices_keep_the_order_they_were_added_in(repository):
    order = Order(ORDER_NO)
    panel = order.add_panel(1)
    added = [Device(DeviceType.CIRCUIT_BREAKER) for _ in range(5)]
    for device in added:
        panel.add_device(device)
    repository.save(order)

    assert [d.id for d in repository.get(ORDER_NO).panel(1).devices] == [d.id for d in added]


def test_second_of_two_concurrent_saves_is_refused(repository):
    repository.save(Order(ORDER_NO))
    alice = repository.get(ORDER_NO)
    bob = repository.get(ORDER_NO)

    alice.add_panel(1)
    repository.save(alice)

    bob.add_panel(2)
    with pytest.raises(ConcurrentModification):
        repository.save(bob)

    assert list(repository.get(ORDER_NO).panels) == [1]  # Alice's change is kept, Bob's is not written


def test_creating_an_order_that_already_exists_is_refused(repository):
    repository.save(Order(ORDER_NO))
    with pytest.raises(ConcurrentModification):
        repository.save(Order(ORDER_NO))


# --- who changed it, and the order list -------------------------------------


def test_who_changed_the_order_last_is_saved(repository):
    order = Order(ORDER_NO)
    order.record_change("ali")
    repository.save(order)

    loaded = repository.get(ORDER_NO)
    assert loaded.last_changed_by == "ali"
    assert loaded.last_changed_at == order.last_changed_at is not None


def test_refused_save_names_who_saved_in_between(repository):
    repository.save(Order(ORDER_NO))
    ayse = repository.get(ORDER_NO)
    ali = repository.get(ORDER_NO)
    ali.record_change("ali")
    repository.save(ali)

    ayse.record_change("ayse")
    with pytest.raises(ConcurrentModification) as error:
        repository.save(ayse)
    assert error.value.changed_by == "ali"


def test_list_summaries_counts_without_loading_devices(repository):
    repository.save(full_order())  # panels 1, 2 and an empty panel 3; two devices, one approved
    repository.save(Order("1111111111"))

    summaries = {s.order_no: s for s in repository.list_summaries()}

    full = summaries[ORDER_NO]
    assert (full.panel_count, full.device_count, full.approved_device_count) == (3, 2, 1)
    assert full.customer == "Test customer"
    empty = summaries["1111111111"]
    assert (empty.panel_count, empty.device_count, empty.approved_device_count) == (0, 0, 0)


def test_list_summaries_puts_the_latest_change_first(repository):
    repository.save(Order(ORDER_NO))
    repository.save(Order("1111111111"))
    order = repository.get(ORDER_NO)
    order.add_panel(1)
    repository.save(order)

    assert [s.order_no for s in repository.list_summaries()] == [ORDER_NO, "1111111111"]


def test_devices_are_found_by_part_of_a_value_in_any_case(repository):
    repository.save(full_order())

    found = repository.find_devices(DeviceQuery("abc0"), ("id_no", "mlfb", "yellow_label"), 20)
    assert [(m.panel_number, m.device_number, m.field, m.value, m.approved) for m in found] == [
        (2, 1, "yellow_label", "-QA1 / -ABC02", True)
    ]
    assert found[0].values["mlfb"] == "3WA1234-5AB67-8CD9"  # every current value comes along
    assert repository.find_devices(DeviceQuery("%"), ("id_no",), 20) == []  # a wildcard is searched for as it is
    assert len(repository.find_devices(DeviceQuery("OE/"), ("id_no", "mlfb"), 20)) == 2  # one match per device


def test_devices_are_listed_by_order_panel_and_type(repository):
    repository.save(full_order())
    repository.save(Order("1111111111"))

    def panels(**query) -> list[int]:
        return [m.panel_number for m in repository.find_devices(DeviceQuery(**query), ("id_no",), 20)]

    assert panels(order_no=ORDER_NO) == [1, 2]  # every device of the order
    assert panels(order_no=ORDER_NO[-4:]) == []  # the order is chosen, not searched for
    assert panels(order_no="1111111111") == []
    assert panels(panel_number=2, device_type="circuit_breaker") == [2]
    assert panels(device_type="voltage_transformer") == []
    (first,) = repository.find_devices(DeviceQuery(panel_number=1), ("id_no",), 20)
    assert (first.field, first.value) == (None, None)
    assert first.values == {"id_no": "OE/123456789012", "in_rating": "1000A", "yellow_label": "-QA1/-AB1"}


def test_history_is_written_with_the_order_and_outlives_a_removed_device(repository):
    order = full_order()
    device_id = order.panel(1).devices[0].id
    order.record("ali", Action.ORDER_CREATED)
    repository.save(order)
    assert order.new_history == []  # written and emptied

    order = repository.get(ORDER_NO)
    order.panel(1).devices[0].second_opinion_pending = False
    order.remove_device(device_id)
    order.record("ayse", Action.DEVICE_REMOVED, device_id=device_id, panel_number=1, detail="with 1 photo")
    repository.save(order)
    repository.add_history(ORDER_NO, [HistoryEntry("ali", Action.REPORT_DOWNLOADED, detail="pdf")])

    entries = repository.history(ORDER_NO, None, 10)
    assert [(e.user, e.action, e.panel_number, e.detail) for e in entries] == [
        ("ali", Action.REPORT_DOWNLOADED, None, "pdf"),
        ("ayse", Action.DEVICE_REMOVED, 1, "with 1 photo"),
        ("ali", Action.ORDER_CREATED, None, None),
    ]
    assert [e.action for e in repository.history(ORDER_NO, device_id, 10)] == [Action.DEVICE_REMOVED]
    assert all(e.at is not None for e in entries)


def test_deleting_an_order_takes_everything_in_it_and_checks_the_version(repository):
    order = full_order()
    order.record("ali", Action.ORDER_CREATED)
    repository.save(order)
    other = Order("1234567891")
    repository.save(other)

    with pytest.raises(ConcurrentModification):
        repository.delete(order.order_no, order.version - 1)
    repository.delete(order.order_no, order.version)

    assert repository.get(order.order_no) is None
    assert repository.history(order.order_no, None, 10) == []
    assert repository.get(other.order_no) is not None  # only that order
    with pytest.raises(OrderNotFound):
        repository.delete(order.order_no, order.version)
