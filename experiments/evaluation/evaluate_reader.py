"""Score the app's own reader (PaddleOcrReader with the rules of each device type) on hand-labelled photos.

The labels live in data/labels/ (git-ignored, like the photos), in one of two forms:
  - JSON, one entry per photo; null means the field is not on that photo:
        {"device_type": "current_transformer",
         "photos": {"ct_01.jpeg": {"ratio": "2000/1A", "serial_no": "12345678", "yellow_label": null}}}
  - CSV with a "file" column and one column per field, the device type taken from the file name
    (circuit_breaker.csv, as made for the OCR comparison); an empty cell means the field is not on that photo.

The photos are in data/raw/<device_type>/. Each field counts as right, wrong, missed (on the photo, not
found) or extra (found although not on the photo). Values are printed only with --show, so the output can go
on a slide. --threshold tries another confidence threshold for "sure" (OCR_CONFIDENCE_THRESHOLD, 0.95 in the
app). --detection-max-side tries a text detection size (OCR_DETECTION_MAX_SIDE, 1280 as in the app;
0 for full size) without changing .env.

Usage (from backend/, so the app and its OCR models are used):
    uv run python ../experiments/evaluation/evaluate_reader.py ../data/labels/circuit_breaker.csv
    uv run python ../experiments/evaluation/evaluate_reader.py ../data/labels/circuit_breaker.csv \\
        --detection-max-side 0
"""

import argparse
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader, PaddleTextRecognizer  # noqa: E402
from app.core.domain.device_types import DEVICE_TYPES, DeviceType  # noqa: E402


def load_labels(path: Path) -> tuple[DeviceType, dict[str, dict[str, str | None]]]:
    if path.suffix == ".json":
        labels = json.loads(path.read_text(encoding="utf-8"))
        return DeviceType(labels["device_type"]), labels["photos"]
    device_type = DeviceType(path.stem)
    fields = DEVICE_TYPES[device_type].field_names  # other columns (view, device, notes) are not scored
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    photos = {row["file"]: {field: (row.get(field) or "").strip() or None for field in fields} for row in rows}
    return device_type, photos


def outcome(want: str | None, got: str | None) -> str:
    if want is None:
        return "extra" if got else "right"
    if got is None:
        return "missed"
    return "right" if got == want else "wrong"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("labels", type=Path)
    parser.add_argument("--show", action="store_true", help="print the values too (not for slides)")
    parser.add_argument(
        "--detection-max-side", type=int, default=1280, help="as OCR_DETECTION_MAX_SIDE; 0 scans at full size"
    )
    parser.add_argument(
        "--threshold", type=float, default=0.95, help="as OCR_CONFIDENCE_THRESHOLD: from here a value counts as sure"
    )
    args = parser.parse_args()

    device_type, labels = load_labels(args.labels)
    photos_dir = REPO_ROOT / "data" / "raw" / device_type.value
    size = args.detection_max_side or None
    reader = PaddleOcrReader(recognizer_factory=lambda: PaddleTextRecognizer(detection_max_side=size))
    reader.warm_up()

    counts: Counter[str] = Counter()
    seconds = []
    for photo, truth in labels.items():
        started = time.perf_counter()
        found = {f.name: f for f in reader.read((photos_dir / photo).read_bytes(), device_type)}
        seconds.append(time.perf_counter() - started)
        for field, want in truth.items():
            got = found.get(field)
            value = got.value if got else None
            result = outcome(want, value)
            sure = got is not None and got.confidence >= args.threshold and not got.corrected
            counts[result] += 1
            if got is not None:
                counts["sure" if sure else "to check"] += 1
                counts["sure and wrong"] += sure and result in ("wrong", "extra")
            shown = f"  want={want!r} got={value!r}" if args.show else ""
            turned = f" turned {got.turn}/4" if got and got.turn else ""
            print(f"{result:6} {photo:28} {field:14} {'sure' if sure else '':4}{turned}{shown}")

    total = sum(counts[k] for k in ("right", "wrong", "missed", "extra"))
    scanned = f"detection max side {size}" if size else "detection at full size"
    scanned += f", threshold {args.threshold}"
    print(
        f"\n{device_type.value}, {scanned}: {counts['right']}/{total} right, {counts['wrong']} wrong, "
        f"{counts['missed']} missed, {counts['extra']} extra; of the values found {counts['sure']} sure "
        f"({counts['sure and wrong']} of them wrong), {counts['to check']} to check; "
        f"{sum(seconds) / len(seconds):.1f} s per photo on average"
    )


if __name__ == "__main__":
    main()
