"""Draw sample panel labels as the brief asks the developer to provide (3.1), with made-up values.

They follow the SIVACON S8 label of the brief (Görsel 2): order number top left, then LOT, PANO SIRA,
TEK H. PANO (the panel number) and TEK H. TIPIK. Drawn as a photo would be: on a grey panel, slightly
turned and soft, so the OCR has something closer to the real thing than a clean drawing.

Usage (from the repository root):
    python experiments/samples/make_panel_label.py         # docs/images/sample-panel-label.jpg
    python experiments/samples/make_panel_label.py --set   # docs/images/panel-labels/: one order with
        three panels, a fourth panel photographed sideways, and a panel of another order
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

IMAGES = Path(__file__).resolve().parents[2] / "docs" / "images"
FONT = "DejaVuSans.ttf"  # comes with Pillow's usual fonts on Linux; any sans font works

# order, panel, typical, quarter turns of the photo (1: the label lies on its side)
SET = [
    ("7024012345", 1, "FCB1", 0),
    ("7024012345", 2, "FCB1", 0),
    ("7024012345", 3, "ACB2", 0),
    ("7024012345", 4, "ACB2", 1),
    ("7024054321", 1, "FCB1", 0),
]


def font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size)


def label(order: str, panel: int, typical: str) -> Image.Image:
    rows = [("LOT", "1"), ("PANO SIRA", f"0020{panel:02d}"), ("TEK H. PANO", str(panel)), ("TEK H. TIPIK", typical)]
    image = Image.new("RGB", (900, 420), (236, 236, 232))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 899, 419), outline=(170, 170, 165), width=4)
    draw.text((30, 24), order, font=font(40), fill=(40, 40, 40))
    draw.text((640, 30), "SIVACON S8", font=font(34), fill=(40, 40, 40))
    draw.rectangle((30, 90, 560, 130), fill=(250, 250, 250))  # the masked line of the brief's photo
    for row, (name, value) in enumerate(rows):
        y = 160 + row * 58
        draw.text((30, y), name, font=font(34), fill=(45, 45, 45))
        draw.text((300, y), f": {value}", font=font(34), fill=(45, 45, 45))
    return image


def photo(order: str, panel: int, typical: str, turns: int = 0) -> Image.Image:
    sheet = Image.new("RGB", (1600, 1200), (150, 152, 150))  # the panel's sheet metal
    turned = label(order, panel, typical).rotate(
        2.5, expand=True, fillcolor=(150, 152, 150), resample=Image.Resampling.BICUBIC
    )
    sheet.paste(turned, (330, 360))
    sheet = sheet.filter(ImageFilter.GaussianBlur(1.2))
    return sheet.rotate(-90 * turns, expand=True) if turns else sheet  # clockwise, as a phone held sideways


def save(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, quality=88)
    print(f"wrote {path.relative_to(IMAGES.parents[1])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", action="store_true", help="the set of panel labels for the test scenarios")
    if not parser.parse_args().set:
        save(photo("7024012345", 12, "FCB1"), IMAGES / "sample-panel-label.jpg")
        return
    for order, panel, typical, turns in SET:
        side = "-sideways" if turns else ""
        save(photo(order, panel, typical, turns), IMAGES / "panel-labels" / f"{order}-panel-{panel}{side}.jpg")


if __name__ == "__main__":
    main()
