"""What a device type declares about its fields."""

from app.core.domain.device_types import CIRCUIT_BREAKER, DEVICE_TYPES, DeviceType, searchable_fields


def test_every_field_knows_its_device_type():
    for spec in DEVICE_TYPES.values():
        assert {field.device_type for field in spec.fields} == {spec.type}


def test_a_breaker_is_identified_by_its_id_number_and_mlfb():
    assert [f.name for f in CIRCUIT_BREAKER.fields if f.identity] == ["mlfb", "id_no"]
    assert CIRCUIT_BREAKER.label == "Circuit breaker"
    assert DEVICE_TYPES[DeviceType.CIRCUIT_BREAKER] is CIRCUIT_BREAKER


def test_the_search_looks_in_the_fields_marked_searchable():
    assert searchable_fields() == ("id_no", "mlfb", "serial_no", "yellow_label")
