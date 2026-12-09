"""PhotoStorage on the local disk (a Docker volume in production).

Every upload is treated as untrusted:
- The file name and the declared content type are ignored. The bytes are opened with Pillow,
  and only real JPEG or PNG images within the size limits are accepted.
- The image is turned upright using its EXIF orientation, then written again as a new JPEG from
  its pixels only. That drops all metadata (GPS position, camera, time) and anything hidden
  in the original file next to the image data.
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

from app.core.domain.errors import InvalidPhoto, PhotoNotFound

ACCEPTED_FORMATS = {"JPEG", "PNG"}
STORED_NAME = re.compile(r"[0-9a-f]{32}\.jpg")


class LocalPhotoStorage:
    def __init__(
        self,
        root: Path,
        *,
        max_bytes: int = 20 * 1024 * 1024,  # 20 MB is far above a phone photo
        max_pixels: int = 50_000_000,  # 50 megapixels; guards against decompression bombs
        jpeg_quality: int = 95,  # high enough that re-encoding does not hurt OCR
    ):
        self._root = root
        self._max_bytes = max_bytes
        self._max_pixels = max_pixels
        self._jpeg_quality = jpeg_quality
        self._root.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes) -> str:
        image = self._open(data)
        upright = ImageOps.exif_transpose(image).convert("RGB")

        buffer = BytesIO()
        upright.save(buffer, format="JPEG", quality=self._jpeg_quality)  # no exif/icc passed: none written

        name = f"{uuid4().hex}.jpg"
        self._write_atomically(name, buffer.getvalue())
        return name

    def load(self, stored_name: str) -> bytes:
        if not STORED_NAME.fullmatch(stored_name):  # e.g. "../../etc/passwd"
            raise PhotoNotFound(stored_name)
        try:
            return (self._root / stored_name).read_bytes()
        except FileNotFoundError:
            raise PhotoNotFound(stored_name) from None

    def _open(self, data: bytes) -> Image.Image:
        if len(data) > self._max_bytes:
            raise InvalidPhoto(f"larger than {self._max_bytes // (1024 * 1024)} MB")
        try:
            image = Image.open(BytesIO(data))  # reads only the header, not the pixels yet
            if image.format not in ACCEPTED_FORMATS:
                raise InvalidPhoto(f"only JPEG and PNG are accepted, got {image.format}")
            width, height = image.size
            if width * height > self._max_pixels:
                raise InvalidPhoto(f"{width}x{height} pixels is more than allowed")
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
