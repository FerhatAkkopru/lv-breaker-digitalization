"""Cuts the region of a stored photo that a value was read from, for showing next to the photo."""

from io import BytesIO

from PIL import Image

from app.adapters.inbound.api.errors import ApiError


def crop_jpeg(photo: bytes, box: tuple[int, int, int, int]) -> bytes:
    x1, y1, x2, y2 = box
    with Image.open(BytesIO(photo)) as image:
        width, height = image.size
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ApiError(422, "invalid_region", f"the region must lie inside the {width}x{height} photo")
        buffer = BytesIO()
        image.crop(box).save(buffer, format="JPEG", quality=95)
        return buffer.getvalue()
