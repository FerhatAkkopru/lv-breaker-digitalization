"""Read the order number and the panel number from photos with the app's own reader, to try the 3.1 rules.

Usage (from backend/, so the app and its OCR models are used):
    uv run python ../experiments/evaluation/read_panel_label.py ../docs/images/sample-panel-label.jpg ../data/raw/x.jpeg

Prints what was found per photo: the value, its confidence, whether it would be taken as sure (0.95 and not
corrected, as for device fields) and whether the photo had to be turned. The values come from your own photos,
so keep this output off the slides when it shows a real order number.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.adapters.outbound.ocr.paddle_ocr_reader import PaddleOcrReader  # noqa: E402


def main() -> None:
    reader = PaddleOcrReader()
    reader.warm_up()
    for path in map(Path, sys.argv[1:]):
        started = time.perf_counter()
        found = {f.name: f for f in reader.read_panel_label(path.read_bytes())}
        print(f"{path.name}  ({time.perf_counter() - started:.1f} s)")
        for name in ("order_no", "panel_number"):
            got = found.get(name)
            if got is None:
                print(f"  {name:13} not found")
                continue
            sure = got.confidence >= 0.95 and not got.corrected
            turned = f", turned {got.turn}/4" if got.turn else ""
            print(f"  {name:13} {got.value:12} {got.confidence:.3f} {'sure' if sure else 'to check'}{turned}")


if __name__ == "__main__":
    main()
