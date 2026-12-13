"""Draw the sample panel label the brief asks the developer to provide (3.1), with made-up values.

It follows the SIVACON S8 label of the brief (Görsel 2): order number top left, then LOT, PANO SIRA,
TEK H. PANO (the panel number) and TEK H. TIPIK. Written as a photo would be: on a grey panel, slightly
turned and soft, so the OCR has something closer to the real thing than a clean drawing.

Usage: python experiments/samples/make_panel_label.py  (writes docs/images/sample-panel-label.jpg)
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[2] / "docs" / "images" / "sample-panel-label.jpg"
FONT = "DejaVuSans.ttf"  # comes with Pillow's usual fonts on Linux; any sans font works
ROWS = [("LOT", "1"), ("PANO SIRA", "002012"), ("TEK H. PANO", "12"), ("TEK H. TIPIK", "FCB1")]


def font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size)


def label() -> Image.Image:
    image = Image.new("RGB", (900, 420), (236, 236, 232))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 899, 419), outline=(170, 170, 165), width=4)
    draw.text((30, 24), "7024012345", font=font(40), fill=(40, 40, 40))
    draw.text((640, 30), "SIVACON S8", font=font(34), fill=(40, 40, 40))
    draw.rectangle((30, 90, 560, 130), fill=(250, 250, 250))  # the masked line of the brief's photo
    for row, (name, value) in enumerate(ROWS):
        y = 160 + row * 58
        draw.text((30, y), name, font=font(34), fill=(45, 45, 45))
        draw.text((300, y), f": {value}", font=font(34), fill=(45, 45, 45))
    return image


def main() -> None:
    photo = Image.new("RGB", (1600, 1200), (150, 152, 150))  # the panel's sheet metal
    turned = label().rotate(2.5, expand=True, fillcolor=(150, 152, 150), resample=Image.Resampling.BICUBIC)
    photo.paste(turned, (330, 360))
    photo = photo.filter(ImageFilter.GaussianBlur(1.2))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    photo.save(OUT, quality=88)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
