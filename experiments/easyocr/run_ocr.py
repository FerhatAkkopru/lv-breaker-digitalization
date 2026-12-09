"""Run EasyOCR on a folder of images and save the raw results.

Produces the same output format as experiments/paddle/run_ocr.py, so both engines
can be scored by the same evaluation script:
  - results.json      : text, confidence and bounding box of every detected line
  - viz/<image>       : the image with detected boxes and their index drawn on it
  - crops/<image>/    : every detected text region as a separate image

Output goes under data/ which is git-ignored, because the images contain real company data.

Usage (from experiments/easyocr):
    uv run python run_ocr.py
    uv run python run_ocr.py --input ../../data/raw/circuit_breaker --run run_01
"""

import argparse
import json
import time
from pathlib import Path

import cv2
import easyocr
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "raw" / "circuit_breaker"
EXPERIMENTS_DIR = REPO_ROOT / "data" / "experiments"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
CROP_PADDING = 8  # pixels added around each box so characters at the edge are not cut off


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run EasyOCR on a folder of images.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Folder with the images")
    parser.add_argument("--run", default="run_01", help="Name of this experiment run")
    return parser.parse_args()


def polygon_to_box(polygon: list) -> list[int]:
    """EasyOCR returns 4 corner points; convert them to [x1, y1, x2, y2] like PaddleOCR's rec_boxes."""
    points = np.array(polygon)
    return [
        int(points[:, 0].min()),
        int(points[:, 1].min()),
        int(points[:, 0].max()),
        int(points[:, 1].max()),
    ]


def save_crops(image: np.ndarray, boxes: list[list[int]], crops_dir: Path) -> None:
    """Cut every detected box out of the original image and save it as its own file."""
    height, width = image.shape[:2]
    crops_dir.mkdir(parents=True, exist_ok=True)

    for index, (x1, y1, x2, y2) in enumerate(boxes):
        x1, y1 = max(x1 - CROP_PADDING, 0), max(y1 - CROP_PADDING, 0)
        x2, y2 = min(x2 + CROP_PADDING, width), min(y2 + CROP_PADDING, height)
        cv2.imwrite(str(crops_dir / f"{index:02d}.png"), image[y1:y2, x1:x2])


def save_visualization(image: np.ndarray, boxes: list[list[int]], path: Path) -> None:
    """Draw every box with its index, so it can be matched with results.json and crops/."""
    canvas = image.copy()
    for index, (x1, y1, x2, y2) in enumerate(boxes):
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (0, 200, 0), 2)
        cv2.putText(canvas, str(index), (x1, max(y1 - 4, 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), canvas)


def main() -> None:
    args = parse_args()
    output_dir = EXPERIMENTS_DIR / args.run / "easyocr"
    output_dir.mkdir(parents=True, exist_ok=True)

    images = sorted(p for p in args.input.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    print(f"Found {len(images)} images in {args.input}")

    # English model, on CPU, so the comparison with PaddleOCR (also on CPU) is fair.
    reader = easyocr.Reader(["en"], gpu=False)

    results = []
    for image_path in images:
        image = cv2.imread(str(image_path))

        start = time.perf_counter()
        detections = reader.readtext(image)
        duration = time.perf_counter() - start

        boxes = [polygon_to_box(polygon) for polygon, _, _ in detections]
        lines = [
            {"text": text, "score": round(float(score), 4), "box": box}
            for (_, text, score), box in zip(detections, boxes)
        ]

        save_visualization(image, boxes, output_dir / "viz" / image_path.name)
        save_crops(image, boxes, output_dir / "crops" / image_path.stem)

        results.append(
            {
                "file": image_path.name,
                "engine": "easyocr",
                "duration_s": round(duration, 3),
                "lines": lines,
            }
        )
        print(f"{image_path.name}: {len(lines)} lines in {duration:.2f}s")

    results_path = output_dir / "results.json"
    results_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved results to {results_path}")


if __name__ == "__main__":
    main()