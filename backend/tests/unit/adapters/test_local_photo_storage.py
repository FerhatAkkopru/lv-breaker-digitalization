"""LocalPhotoStorage with images generated in the test, never real photos."""

from io import BytesIO

import pytest
from PIL import Image

from app.adapters.outbound.storage.local_photo_storage import LocalPhotoStorage
from app.core.domain.errors import InvalidPhoto, PhotoNotFound

EXIF_ORIENTATION = 0x0112
EXIF_MAKE = 0x010F
EXIF_GPS_IFD = 0x8825


def image_bytes(fmt="JPEG", size=(200, 100), exif=None) -> bytes:
    buffer = BytesIO()
    image = Image.new("RGB", size, "white")
    image.paste("black", (0, 0, 20, 20))  # a mark in the top-left corner
    kwargs = {"exif": exif} if exif is not None else {}
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def open_stored(storage, name) -> Image.Image:
    return Image.open(BytesIO(storage.load(name)))


@pytest.fixture
def storage(tmp_path):
    return LocalPhotoStorage(tmp_path / "photos")


# --- accepted -------------------------------------------------------------


def test_jpeg_is_stored_under_a_random_name(storage, tmp_path):
    name = storage.save(image_bytes())
    assert len(name) == 36 and name.endswith(".jpg")
    assert (tmp_path / "photos" / name).is_file()
    assert open_stored(storage, name).format == "JPEG"


def test_png_is_accepted_and_stored_as_jpeg(storage):
    assert open_stored(storage, storage.save(image_bytes("PNG"))).format == "JPEG"


def test_every_photo_gets_its_own_name(storage):
    data = image_bytes()
    assert storage.save(data) != storage.save(data)


# --- cleaned --------------------------------------------------------------


def test_metadata_such_as_gps_and_camera_is_removed(storage):
    exif = Image.Exif()
    exif[EXIF_MAKE] = "Some phone"
    exif[EXIF_GPS_IFD] = {1: "N", 2: (40.0, 46.0, 0.0)}
    name = storage.save(image_bytes(exif=exif))

    stored = open_stored(storage, name)
    assert len(stored.getexif()) == 0
    assert "icc_profile" not in stored.info


def test_sideways_photo_is_turned_upright_before_metadata_is_removed(storage):
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = 6  # "rotate 90 degrees clockwise to display"
    name = storage.save(image_bytes(size=(200, 100), exif=exif))

    stored = open_stored(storage, name)
    assert stored.size == (100, 200)  # width and height swapped: the pixels were rotated
    assert stored.getpixel((stored.width - 5, 5))[0] < 50  # the black mark moved to the top-right


def test_a_photo_the_person_turned_is_stored_turned(storage):
    stored = open_stored(storage, storage.save(image_bytes(size=(200, 100)), turn=1))

    assert stored.size == (100, 200)  # a quarter clockwise: the label stands upright


def test_large_photo_is_scaled_down_keeping_its_shape(tmp_path):
    storage = LocalPhotoStorage(tmp_path, max_side=500)
    stored = open_stored(storage, storage.save(image_bytes(size=(2000, 1000))))
    assert stored.size == (500, 250)


def test_large_png_is_scaled_down_too(tmp_path):
    storage = LocalPhotoStorage(tmp_path, max_side=500)
    assert open_stored(storage, storage.save(image_bytes("PNG", size=(1000, 2000)))).size == (250, 500)


def test_small_photo_is_never_enlarged(tmp_path):
    storage = LocalPhotoStorage(tmp_path, max_side=500)
    assert open_stored(storage, storage.save(image_bytes(size=(200, 100)))).size == (200, 100)


def test_sideways_large_photo_is_turned_and_scaled(tmp_path):
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = 6
    storage = LocalPhotoStorage(tmp_path, max_side=500)
    stored = open_stored(storage, storage.save(image_bytes(size=(2000, 1000), exif=exif)))
    assert stored.size == (250, 500)


def test_no_temporary_files_are_left_behind(storage, tmp_path):
    storage.save(image_bytes())
    assert [p.name for p in (tmp_path / "photos").iterdir() if p.name.startswith(".")] == []


# --- rejected -------------------------------------------------------------


def test_text_file_named_like_a_photo_is_rejected(storage):
    with pytest.raises(InvalidPhoto):
        storage.save(b"<html><script>alert(1)</script></html>")


def test_other_image_formats_are_rejected(storage):
    with pytest.raises(InvalidPhoto, match="GIF"):
        storage.save(image_bytes("GIF"))


def test_truncated_jpeg_is_rejected(storage):
    data = image_bytes(size=(400, 400))
    with pytest.raises(InvalidPhoto):
        storage.save(data[: len(data) // 2])


def test_file_over_the_size_limit_is_rejected(tmp_path):
    storage = LocalPhotoStorage(tmp_path, max_bytes=100)
    with pytest.raises(InvalidPhoto, match="larger than"):
        storage.save(image_bytes())


def test_image_with_too_many_pixels_is_rejected(tmp_path):
    storage = LocalPhotoStorage(tmp_path, max_jpeg_pixels=1000)
    with pytest.raises(InvalidPhoto, match="pixels"):
        storage.save(image_bytes(size=(200, 100)))


def test_png_has_its_own_lower_pixel_limit(tmp_path):
    # a PNG cannot be decoded at a reduced scale, so it is held to a lower limit than a JPEG
    storage = LocalPhotoStorage(tmp_path, max_png_pixels=1000)
    storage.save(image_bytes("JPEG", size=(200, 100)))
    with pytest.raises(InvalidPhoto, match="pixels"):
        storage.save(image_bytes("PNG", size=(200, 100)))


def test_rejected_upload_writes_nothing(tmp_path):
    storage = LocalPhotoStorage(tmp_path / "photos")
    with pytest.raises(InvalidPhoto):
        storage.save(b"not an image")
    assert list((tmp_path / "photos").iterdir()) == []


# --- loading --------------------------------------------------------------


@pytest.mark.parametrize("name", ["../../etc/passwd", "photo.jpg", "/tmp/x.jpg", ""])
def test_names_the_storage_did_not_generate_are_refused(storage, name):
    with pytest.raises(PhotoNotFound):
        storage.load(name)


def test_unknown_photo_raises(storage):
    with pytest.raises(PhotoNotFound):
        storage.load("0" * 32 + ".jpg")


def test_crop_returns_the_region_clipped_to_the_photo(storage):
    name = storage.save(image_bytes(size=(200, 100)))
    crop = Image.open(BytesIO(storage.crop(name, (150, 50, 260, 140))))
    assert crop.size == (50, 50)  # the part outside the photo is left out


def test_crop_outside_the_photo_is_refused(storage):
    name = storage.save(image_bytes(size=(200, 100)))
    with pytest.raises(ValueError):
        storage.crop(name, (300, 300, 400, 400))


def test_delete_removes_the_photo_and_ignores_unknown_names(storage, tmp_path):
    name = storage.save(image_bytes())
    storage.delete(name)
    storage.delete(name)  # already gone: no error
    storage.delete("../../etc/passwd")  # never touches anything outside the storage
    with pytest.raises(PhotoNotFound):
        storage.load(name)


def test_a_crop_of_a_sideways_label_is_turned_upright(storage):
    name = storage.save(image_bytes())

    crop = Image.open(BytesIO(storage.crop(name, (10, 10, 70, 40), turn=1)))

    assert crop.size == (30, 60)  # 60 wide and 30 high, turned a quarter
