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


def test_ocr_models_default_to_the_measured_ones_and_can_be_changed():
    assert Settings.from_env(BASE).ocr_recognition_model == "PP-OCRv6_medium_rec"
    changed = Settings.from_env({**BASE, "OCR_RECOGNITION_MODEL": "PP-OCRv7_rec", "OCR_RECOGNITION_MODEL_DIR": "/models/ours"})
    assert (changed.ocr_recognition_model, changed.ocr_recognition_model_dir) == ("PP-OCRv7_rec", "/models/ours")


def test_onednn_is_off_unless_turned_on():
    assert Settings.from_env(BASE).ocr_enable_mkldnn is False
    assert Settings.from_env({**BASE, "OCR_ENABLE_MKLDNN": "true"}).ocr_enable_mkldnn is True


def test_reading_worker_settings_have_sensible_defaults_and_limits():
    settings = Settings.from_env(BASE)
    assert (settings.reading_idle_seconds, settings.reading_lease_minutes, settings.reading_max_attempts) == (1.0, 10, 3)
    with pytest.raises(SettingsError, match="READING_MAX_ATTEMPTS"):
        Settings.from_env({**BASE, "READING_MAX_ATTEMPTS": "0"})
