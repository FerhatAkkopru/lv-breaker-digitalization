"""PhotoStorage on the local disk (a Docker volume in production).

Every upload is treated as untrusted:
- The file name and the declared content type are ignored. The bytes are opened with Pillow,
  and only real JPEG or PNG images within the size limits are accepted.
- The image is turned upright using its EXIF orientation, made smaller if its longest side is
  above max_side, then written again as a new JPEG from its pixels only. That drops all metadata
  (GPS position, camera, time) and anything hidden in the original file next to the image data.
- Size: phone photos range from about 2 MP (sent through a messenger) to 200 MP. OCR does not
  need more than a few megapixels: the sample photos are 1200x1600 and OCR read 32 of 33 fields.
  So large photos are accepted and scaled down instead of refused. A JPEG is decoded directly
  at a reduced scale (Pillow's draft mode), so even a 200 MP photo never sits in memory at full size.
- The stored name is a random UUID, so a crafted file name cannot reach another folder,
  overwrite another photo or be guessed.
- The file is written under a temporary name and renamed when complete, so a crash never
  leaves half a photo behind.
"""

import os
import re
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from app.adapters.upright import upright
from app.core.domain.errors import InvalidPhoto, PhotoNotFound

ACCEPTED_FORMATS = {"JPEG", "PNG"}
STORED_NAME = re.compile(r"[0-9a-f]{32}\.jpg")


class LocalPhotoStorage:
    def __init__(
        self,
        root: Path,
        *,
        max_bytes: int = 40 * 1024 * 1024,  # covers 200 MP phone JPEGs
        max_side: int = 4000,  # longest side kept; about 12 MP, more than OCR needs
        max_jpeg_pixels: int = 250_000_000,  # JPEGs are decoded at reduced scale, so this can be high
        max_png_pixels: int = 50_000_000,  # PNGs are decoded at full size; guards against decompression bombs
        jpeg_quality: int = 95,  # high enough that re-encoding does not hurt OCR
    ):
        self._root = root
        self._max_bytes = max_bytes
        self._max_side = max_side
        self._max_pixels = {"JPEG": max_jpeg_pixels, "PNG": max_png_pixels}
        self._jpeg_quality = jpeg_quality
        self._root.mkdir(parents=True, exist_ok=True)
        # Pillow refuses images above its own global limit before we can decode them at a reduced
        # scale; our per-format limits above are the ones that apply.
        Image.MAX_IMAGE_PIXELS = max(Image.MAX_IMAGE_PIXELS or 0, max_jpeg_pixels, max_png_pixels)

    def save(self, data: bytes, turn: int = 0) -> str:
        name = f"{uuid4().hex}.jpg"
        self._write_atomically(name, self.cleaned(data, turn))
        return name

    def cleaned(self, data: bytes, turn: int = 0) -> bytes:
        image = self._open(data)
        # as the camera held it (EXIF), then as the person turned it on the screen before uploading
        photo = upright(ImageOps.exif_transpose(image).convert("RGB"), turn)
        photo.thumbnail((self._max_side, self._max_side), Image.Resampling.LANCZOS)  # only ever shrinks

        buffer = BytesIO()
        photo.save(buffer, format="JPEG", quality=self._jpeg_quality)  # no exif/icc passed: none written
        return buffer.getvalue()

    def load(self, stored_name: str) -> bytes:
        if not STORED_NAME.fullmatch(stored_name):  # e.g. "../../etc/passwd"
            raise PhotoNotFound(stored_name)
        try:
            return (self._root / stored_name).read_bytes()
        except FileNotFoundError:
            raise PhotoNotFound(stored_name) from None

    def crop(self, stored_name: str, box: tuple[int, int, int, int], turn: int = 0) -> bytes:
        """The region of a stored photo, clipped to the photo and turned upright, as a JPEG."""
        with Image.open(BytesIO(self.load(stored_name))) as image:
            width, height = image.size
            x1, y1, x2, y2 = max(box[0], 0), max(box[1], 0), min(box[2], width), min(box[3], height)
            if x1 >= x2 or y1 >= y2:
                raise ValueError(f"the region {box} lies outside the {width}x{height} photo")
            buffer = BytesIO()
            upright(image.crop((x1, y1, x2, y2)), turn).save(buffer, format="JPEG", quality=self._jpeg_quality)
            return buffer.getvalue()

    def delete(self, stored_name: str) -> None:
        if not STORED_NAME.fullmatch(stored_name):
            return  # not a name this storage could have given, so there is nothing of ours to delete
        (self._root / stored_name).unlink(missing_ok=True)

    def _open(self, data: bytes) -> Image.Image:
        if len(data) > self._max_bytes:
            raise InvalidPhoto(f"larger than {self._max_bytes // (1024 * 1024)} MB")
        try:
            image = Image.open(BytesIO(data))  # reads only the header, not the pixels yet
            if image.format not in ACCEPTED_FORMATS:
                raise InvalidPhoto(f"only JPEG and PNG are accepted, got {image.format}")
            width, height = image.size
            if width * height > self._max_pixels[image.format]:
                raise InvalidPhoto(f"{width}x{height} pixels is more than allowed")
            if image.format == "JPEG" and max(width, height) > self._max_side:
                scale = self._max_side / max(width, height)
                image.draft("RGB", (round(width * scale), round(height * scale)))  # decode at 1/2, 1/4 or 1/8
            image.load()  # decodes the pixels; fails on broken or truncated files
            return image
        except InvalidPhoto:
            raise
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
            raise InvalidPhoto("not a readable image") from error

    def _write_atomically(self, name: str, content: bytes) -> None:
        temporary = self._root / f".{name}.tmp"
        temporary.write_bytes(content)
        os.replace(temporary, self._root / name)  # atomic on the same file system

