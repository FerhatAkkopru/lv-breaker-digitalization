"""Reading a panel's label: what is offered, and what is marked for a person to check. Values are made up."""

from app.core.ports.ocr_reader import DetectedField
from app.core.use_cases.read_panel_label import ReadPanelLabel
from tests.unit.core.fakes import InMemoryPhotoStorage

PHOTO = b"\xff\xd8 a panel label"


class PanelLabelReader:
    def __init__(self, *found: DetectedField):
        self.found = list(found)
        self.read: list[bytes] = []

    def read_panel_label(self, image: bytes) -> list[DetectedField]:
        self.read.append(image)
        return self.found


def test_values_read_reliably_are_offered_as_they_are_and_the_others_are_marked():
    reader = PanelLabelReader(
        DetectedField("order_no", "7024012345", 0.99, False),
        DetectedField(
            "panel_number", "12", 0.97, True
        ),  # a look-alike fixed: a person checks it
    )

    label = ReadPanelLabel(reader, InMemoryPhotoStorage()).execute(PHOTO)

    assert (label.order_no.value, label.order_no.reliable) == ("7024012345", True)
    assert (label.panel_number.value, label.panel_number.reliable) == ("12", False)


def test_a_value_below_the_threshold_is_marked_for_a_person():
    reader = PanelLabelReader(DetectedField("order_no", "7024012345", 0.94, False))

    label = ReadPanelLabel(reader, InMemoryPhotoStorage(), threshold=0.95).execute(
        PHOTO
    )

    assert label.order_no.reliable is False
    assert label.panel_number is None


def test_values_that_do_not_fit_their_format_are_not_offered():
    reader = PanelLabelReader(
        DetectedField("order_no", "702401234", 0.99, False),  # 9 digits
        DetectedField("panel_number", "0", 0.99, False),
    )

    label = ReadPanelLabel(reader, InMemoryPhotoStorage()).execute(PHOTO)

    assert (label.order_no, label.panel_number) == (None, None)


def test_the_photo_is_read_upright_as_the_person_turned_it_and_not_stored():
    reader = PanelLabelReader()
    storage = InMemoryPhotoStorage()

    ReadPanelLabel(reader, storage).execute(PHOTO, turn=1)

    assert reader.read == [storage.cleaned(PHOTO, 1)]
    assert storage.files == {}
