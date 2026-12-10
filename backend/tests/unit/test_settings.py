"""Settings from the environment."""

from pathlib import Path

import pytest

from app.settings import Settings, SettingsError

BASE = {"DATABASE_URL": "postgresql+psycopg://user:pw@localhost/db"}


def test_defaults_match_what_was_decided():
    settings = Settings.from_env(BASE)
    assert settings.ocr_confidence_threshold == 0.95
    assert settings.photo_max_bytes == 40 * 1024 * 1024
    assert settings.photo_max_side == 4000
    assert settings.photos_per_upload == 5
    assert settings.demo_users == ("ali", "ayse")
    assert settings.photo_dir == Path("../data/photos")


def test_values_are_read_from_the_environment():
    settings = Settings.from_env(
        {**BASE, "OCR_CONFIDENCE_THRESHOLD": "0.9", "PHOTO_MAX_MB": "60", "DEMO_USERS": "ali, ayse ,mehmet"}
    )
    assert settings.ocr_confidence_threshold == 0.9
    assert settings.photo_max_bytes == 60 * 1024 * 1024
    assert settings.demo_users == ("ali", "ayse", "mehmet")


def test_missing_database_url_is_named():
    with pytest.raises(SettingsError, match="DATABASE_URL"):
        Settings.from_env({})


@pytest.mark.parametrize(
    ("name", "value"), [("OCR_CONFIDENCE_THRESHOLD", "high"), ("OCR_CONFIDENCE_THRESHOLD", "1.5"), ("PHOTOS_PER_UPLOAD", "0")]
)
def test_bad_numbers_are_refused_with_the_setting_name(name, value):
    with pytest.raises(SettingsError, match=name):
        Settings.from_env({**BASE, name: value})


@pytest.mark.parametrize(("raw", "expected"), [("true", True), ("1", True), ("False", False), ("", False)])
def test_ocr_preload_flag(raw, expected):
    assert Settings.from_env({**BASE, "OCR_PRELOAD": raw}).ocr_preload is expected


def test_unclear_flag_is_refused():
    with pytest.raises(SettingsError, match="OCR_PRELOAD"):
        Settings.from_env({**BASE, "OCR_PRELOAD": "maybe"})
