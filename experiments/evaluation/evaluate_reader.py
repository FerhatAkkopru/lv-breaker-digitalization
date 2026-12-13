"""Score the app's own reader (PaddleOcrReader with the rules of each device type) on hand-labelled photos.

The labels are a JSON file in data/labels/ (git-ignored, like the photos), one entry per photo:

    {"device_type": "current_transformer",
     "photos": {"ct_01.jpeg": {"ratio": "2000/1A", "serial_no": "12345678", "yellow_label": null}, ...}}

null means the field is not on that photo: finding nothing is then right. The photos are in
data/raw/<device_type>/. Values are printed only with --show, so the output can go on a slide.

Usage (from backend/, so the app and its OCR models are used):
    uv run python ../experiments/evaluation/evaluate_reader.py ../data/labels/transformers.json
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader  # noqa: E402
from app.core.domain.device_types import DeviceType  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("labels", type=Path)
    parser.add_argument("--show", action="store_true", help="print the values too (not for slides)")
    args = parser.parse_args()

    labels = json.loads(args.labels.read_text())
    device_type = DeviceType(labels["device_type"])
    photos_dir = REPO_ROOT / "data" / "raw" / device_type.value
    reader = PaddleOcrReader()
    reader.warm_up()

    outcome: Counter[str] = Counter()
    seconds = []
    for photo, truth in labels["photos"].items():
        started = time.perf_counter()
        found = {f.name: f for f in reader.read((photos_dir / photo).read_bytes(), device_type)}
        seconds.append(time.perf_counter() - started)
        for field, want in truth.items():
            got = found.get(field)
            value = got.value if got else None
            result = "right" if value == want else ("missed" if value is None else "wrong")
            sure = got is not None and got.confidence >= 0.95 and not got.corrected
            outcome[result] += 1
            outcome["sure" if sure else "to check"] += got is not None
            shown = f"  want={want!r} got={value!r}" if args.show else ""
            turned = f" turned {got.turn}/4" if got and got.turn else ""
            print(f"{result:6} {photo:24} {field:14} {'sure' if sure else '':4}{turned}{shown}")

    total = outcome["right"] + outcome["wrong"] + outcome["missed"]
    print(
        f"\n{device_type.value}: {outcome['right']}/{total} right, {outcome['wrong']} wrong, "
        f"{outcome['missed']} missed; of the values found {outcome['sure']} sure, {outcome['to check']} to check; "
        f"{sum(seconds) / len(seconds):.1f} s per photo on average"
    )


if __name__ == "__main__":
    main()
