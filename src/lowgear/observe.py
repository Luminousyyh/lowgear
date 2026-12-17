"""Turn a raw screen capture into the image + text a vision model receives."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageDraw

from .backends.base import Backend
from .fonts import load_font

GRID_STEP = 100


@dataclass(frozen=True)
class Observation:
    goal: str
    step: int
    max_steps: int
    image: Image.Image
    jpeg: bytes
    screen_size: tuple[int, int]
    cursor: tuple[int, int] | None
    history: tuple[str, ...]
    view: str = ""
    values: tuple[tuple[str, str], ...] = ()

    @property
    def image_size(self) -> tuple[int, int]:
        return self.image.size


def _grid_overlay(image: Image.Image) -> Image.Image:
    base = image.convert("RGB")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width, height = base.size
    font = load_font(11, True)
    line_color = (24, 24, 20, 46)
    text_color = (72, 54, 26, 235)
    pill = (255, 249, 235, 218)

    for x in range(GRID_STEP, width, GRID_STEP):
        draw.line((x, 0, x, height), fill=line_color, width=1)
        label = str(x)
        box = (x + 2, 2, x + 8 + font.getlength(label), 16)
        draw.rounded_rectangle(box, radius=3, fill=pill)
        draw.text((x + 5, 3), label, font=font, fill=text_color)
    for y in range(GRID_STEP, height, GRID_STEP):
        draw.line((0, y, width, y), fill=line_color, width=1)
        label = str(y)
        box = (2, y + 2, 8 + font.getlength(label), y + 16)
        draw.rounded_rectangle(box, radius=3, fill=pill)
        draw.text((5, y + 3), label, font=font, fill=text_color)
    return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")


def prepare_image(image: Image.Image, max_width: int = 1280) -> tuple[Image.Image, bytes]:
    """Resize (if needed), annotate with a coordinate grid, and JPEG-encode."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    if width > max_width > 0:
        ratio = max_width / width
        rgb = rgb.resize((max_width, max(1, round(height * ratio))), Image.Resampling.LANCZOS)
    annotated = _grid_overlay(rgb)
    buffer = io.BytesIO()
    annotated.save(buffer, format="JPEG", quality=82, optimize=True)
    return annotated, buffer.getvalue()


def build_observation(
    backend: Backend,
    goal: str,
    step: int,
    max_steps: int,
    history: list[str] | tuple[str, ...],
    max_width: int = 1280,
) -> Observation:
    capture = backend.capture()
    image, jpeg = prepare_image(capture.image, max_width=max_width)
    return Observation(
        goal=goal,
        step=step,
        max_steps=max_steps,
        image=image,
        jpeg=jpeg,
        screen_size=capture.screen_size,
        cursor=capture.cursor,
        history=tuple(history[-4:]),
        view=getattr(capture, "view", "") or "",
        values=getattr(capture, "values", ()),
    )
