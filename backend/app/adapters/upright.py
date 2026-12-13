"""Turning a cut-out region so its text stands upright: shared by the photo storage and the crop endpoint."""

from PIL import Image

# PIL turns counter-clockwise: a quarter clockwise is its 270
_TURNS = {1: Image.Transpose.ROTATE_270, 2: Image.Transpose.ROTATE_180, 3: Image.Transpose.ROTATE_90}


def upright(image: Image.Image, turn: int) -> Image.Image:
    """The image turned `turn` quarters clockwise (0 leaves it as it is)."""
    return image.transpose(_TURNS[turn % 4]) if turn % 4 else image
