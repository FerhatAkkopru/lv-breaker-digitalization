"""Settings read from the environment (.env locally, the container environment in Docker).

Every number that may need tuning lives here instead of in the code, with a default that
matches what was measured or decided so far.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    """A setting is missing or cannot be read; the message names it."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    photo_dir: Path
    demo_users: tuple[str, ...]
    ocr_confidence_threshold: float = 0.95  # from the OCR experiment, see README
    photo_max_bytes: int = 40 * 1024 * 1024
    photo_max_side: int = 4000
    photos_per_upload: int = 5
    ocr_detection_model: str = "PP-OCRv6_medium_det"
    ocr_recognition_model: str = "PP-OCRv6_medium_rec"
    ocr_recognition_model_dir: str | None = None  # a fine-tuned model on disk, used instead of the named one
    ocr_enable_mkldnn: bool = False  # oneDNN crashes in PaddlePaddle 3.3.x on x86; see paddle_ocr_reader.py
    # Text detection scales the photo so its longest side is at most this many pixels; None = full size.
    # Detection is most of the reading time; 1280 measured 23-31% faster with the same results on all three
    # device types (README), 960 lost small print.
    ocr_detection_max_side: int | None = 1280
    reading_idle_seconds: float = 1.0  # how often an idle worker looks at the queue
    reading_lease_minutes: int = 10  # a photo held longer by a silent worker is given to another one
    reading_max_attempts: int = 3  # tries before a photo is marked as failed
    # Second opinion of a vision LLM on fields the OCR is not sure about. A Pydantic AI model name,
    # "<provider>:<model>", e.g. "openrouter:openrouter/free"; empty means no second opinion.
    # The provider's API key is read by the provider itself from its usual variable (OPENROUTER_API_KEY),
    # so the key never sits in this object and cannot end up in a log line that prints the settings.
    llm_model: str | None = None
    llm_timeout_seconds: float = 20.0  # one answer; a slow or silent LLM must not hold the reading worker

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        return cls(
            database_url=_required(env, "DATABASE_URL"),
            photo_dir=Path(env.get("PHOTO_DIR", "../data/photos")),
            demo_users=tuple(name.strip() for name in env.get("DEMO_USERS", "ali,ayse").split(",") if name.strip()),
            ocr_confidence_threshold=_number(env, "OCR_CONFIDENCE_THRESHOLD", 0.95, float, 0.0, 1.0),
            photo_max_bytes=_number(env, "PHOTO_MAX_MB", 40, int, 1, 200) * 1024 * 1024,
            photo_max_side=_number(env, "PHOTO_MAX_SIDE", 4000, int, 500, 20000),
            photos_per_upload=_number(env, "PHOTOS_PER_UPLOAD", 5, int, 1, 50),
            ocr_detection_model=env.get("OCR_DETECTION_MODEL", "").strip() or "PP-OCRv6_medium_det",
            ocr_recognition_model=env.get("OCR_RECOGNITION_MODEL", "").strip() or "PP-OCRv6_medium_rec",
            ocr_recognition_model_dir=env.get("OCR_RECOGNITION_MODEL_DIR", "").strip() or None,
            ocr_enable_mkldnn=_flag(env, "OCR_ENABLE_MKLDNN", False),
            ocr_detection_max_side=_detection_size(env),
            reading_idle_seconds=_number(env, "READING_IDLE_SECONDS", 1.0, float, 0.1, 60.0),
            reading_lease_minutes=_number(env, "READING_LEASE_MINUTES", 10, int, 1, 120),
            reading_max_attempts=_number(env, "READING_MAX_ATTEMPTS", 3, int, 1, 10),
            llm_model=_model_name(env, "LLM_MODEL"),
            llm_timeout_seconds=_number(env, "LLM_TIMEOUT_SECONDS", 20.0, float, 1.0, 120.0),
        )


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise SettingsError(f"{name} is not set")
    return value


def _model_name(env: Mapping[str, str], name: str) -> str | None:
    raw = env.get(name, "").strip()
    if not raw:
        return None
    provider, _, model = raw.partition(":")
    if not provider or not model:
        raise SettingsError(f"{name} must look like <provider>:<model>, e.g. openrouter:openrouter/free, got {raw!r}")
    return raw


def _flag(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name, "").strip().lower()
    if raw == "":
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise SettingsError(f"{name} must be true or false, got {raw!r}")


def _detection_size(env: Mapping[str, str]) -> int | None:
    """OCR_DETECTION_MAX_SIDE: 1280 when empty, 0 scans at full size; else 320 to 4000 pixels (smaller loses text)."""
    value = _number(env, "OCR_DETECTION_MAX_SIDE", 1280, int, 0, 4000)
    if 0 < value < 320:
        raise SettingsError(f"OCR_DETECTION_MAX_SIDE must be 0 (full size) or 320 to 4000, got {value}")
    return value or None


def _number(env, name, default, kind, low, high):
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = kind(raw)
    except ValueError:
        raise SettingsError(f"{name} must be a {kind.__name__}, got {raw!r}") from None
    if not low <= value <= high:
        raise SettingsError(f"{name} must be between {low} and {high}, got {value}")
    return value
