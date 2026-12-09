"""Smoke test: the real PaddleOCR on one real photo, through the same steps as the application.

Skipped unless OCR_SAMPLE_PHOTO points to a breaker photo on this computer, e.g.
    OCR_SAMPLE_PHOTO=../data/raw/circuit_breaker/<photo>.jpeg uv run pytest -s tests/integration/test_paddle_ocr_smoke.py
The photo stays in the git-ignored data/ folder; this test only prints what was read.
"""

import os
from pathlib import Path

import pytest

from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader
from app.adapters.outbound.storage.local_photo_storage import LocalPhotoStorage
from app.core.domain.device_types import CIRCUIT_BREAKER, DeviceType

SAMPLE = os.environ.get("OCR_SAMPLE_PHOTO")


@pytest.mark.skipif(not SAMPLE, reason="OCR_SAMPLE_PHOTO is not set")
def test_real_photo_is_read_end_to_end(tmp_path):
    storage = LocalPhotoStorage(tmp_path)
    stored = storage.load(storage.save(Path(SAMPLE).read_bytes()))  # upright, without metadata

    found = PaddleOcrReader().read(stored, DeviceType.CIRCUIT_BREAKER)

    for field in found:
        status = "valid" if CIRCUIT_BREAKER.field(field.name).validate(field.value) else "INVALID FORMAT"
        print(f"{field.name:<13} {field.value:<22} {field.confidence:.3f}  corrected={field.corrected}  "
              f"crop={len(field.crop or b'')} bytes  {status}")

    assert found, "PaddleOCR found none of the breaker fields on this photo"
    assert all(field.crop for field in found)
