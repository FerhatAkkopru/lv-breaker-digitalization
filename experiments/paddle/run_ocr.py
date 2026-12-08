"""Run PaddleOCR on a folder of images and save the raw results.

For every image this script saves:
  - results.json      : text, confidence and bounding box of every detected line
  - viz/<image>       : the image with detected boxes drawn on it (PaddleOCR's own visualization)
  - crops/<image>/    : every detected text region as a separate image, so we can see what OCR looked at

Output goes under data/ which is git-ignored, because the images contain real company data.

Usage (from experiments/paddle):
    uv run python run_ocr.py
    uv run python run_ocr.py --input ../../data/raw/circuit_breaker --run run_01
"""

import argparse
import json
import time
from pathlib import Path

import cv2
from paddleocr import PaddleOCR

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "raw" / "circuit_breaker"
EXPERIMENTS_DIR = REPO_ROOT / "data" / "experiments"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
CROP_PADDING = 8  # pixels added around each box so characters at the edge are not cut off


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run PaddleOCR on a folder of images.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Folder with the images")
    parser.add_argument("--run", default="run_01", help="Name of this experiment run")
    return parser.parse_args()


def save_crops(image_path: Path, boxes: list[list[int]], crops_dir: Path) -> None:
    """Cut every detected box out of the original image and save it as its own file."""
    image = cv2.imread(str(image_path))
    height, width = image.shape[:2]
    crops_dir.mkdir(parents=True, exist_ok=True)

    for index, (x1, y1, x2, y2) in enumerate(boxes):
        x1, y1 = max(x1 - CROP_PADDING, 0), max(y1 - CROP_PADDING, 0)
        x2, y2 = min(x2 + CROP_PADDING, width), min(y2 + CROP_PADDING, height)
        cv2.imwrite(str(crops_dir / f"{index:02d}.png"), image[y1:y2, x1:x2])


def main() -> None:
    args = parse_args()
    output_dir = EXPERIMENTS_DIR / args.run / "paddle"
    output_dir.mkdir(parents=True, exist_ok=True)

    images = sorted(p for p in args.input.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    print(f"Found {len(images)} images in {args.input}")

    # The labels are printed Latin text, so we use the English model.
    # Document orientation / unwarping are turned off: our photos are not scanned documents.
    ocr = PaddleOCR(
        lang="en",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
    )

    results = []
    for image_path in images:
        start = time.perf_counter()
        prediction = ocr.predict(str(image_path))[0]
        duration = time.perf_counter() - start

        boxes = [[int(v) for v in box] for box in prediction["rec_boxes"]]
        lines = [
            {"text": text, "score": round(float(score), 4), "box": box}
            for text, score, box in zip(prediction["rec_texts"], prediction["rec_scores"], boxes)
        ]

        prediction.save_to_img(str(output_dir / "viz"))
        save_crops(image_path, boxes, output_dir / "crops" / image_path.stem)

        results.append(
            {
                "file": image_path.name,
                "engine": "paddleocr",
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