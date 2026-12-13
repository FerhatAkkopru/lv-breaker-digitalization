"""Which reading rules a device type gets. All values are made up."""

from app.adapters.outbound.ocr import field_rules
from app.adapters.outbound.ocr.label_text import Line
from app.core.domain.device_types import CIRCUIT_BREAKER, DeviceType


def test_a_breaker_is_read_with_the_breaker_rules():
    found = field_rules.extract(DeviceType.CIRCUIT_BREAKER, [Line("ID-No.: OE/123456789012", 0.99, (0, 0, 100, 20))])

    assert set(found) == set(CIRCUIT_BREAKER.field_names)
    assert found["id_no"].value == "OE/123456789012"


def test_a_type_without_rules_is_left_to_a_person(monkeypatch):
    monkeypatch.setattr(field_rules, "EXTRACTORS", {})
    monkeypatch.setattr(field_rules, "FITTERS", {})

    assert not field_rules.has_rules(DeviceType.CIRCUIT_BREAKER)
    assert field_rules.extract(DeviceType.CIRCUIT_BREAKER, [Line("OE/123456789012", 0.99, (0, 0, 1, 1))]) == {}
    assert field_rules.fit_answer(DeviceType.CIRCUIT_BREAKER, "id_no", "OE/123456789012") is None


def test_an_answer_is_fitted_with_the_rules_of_its_type():
    assert field_rules.fit_answer(DeviceType.CIRCUIT_BREAKER, "mlfb", "3WA1110-3AE02-1AAO") == "3WA1110-3AE02-1AA0"
    assert field_rules.fit_answer(None, "mlfb", "3WA1110-3AE02-1AAO") is None
