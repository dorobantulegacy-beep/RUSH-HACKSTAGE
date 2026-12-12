"""Local image and text layout shared by the photo and Reel renderers."""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class FittedText:
    lines: str
    font: ImageFont.FreeTypeFont
    bounds: tuple[int, int, int, int]
    spacing: int

    @property
    def width(self) -> int:
        return self.bounds[2] - self.bounds[0]

    @property
    def height(self) -> int:
        return self.bounds[3] - self.bounds[1]

    def draw(self, target: ImageDraw.ImageDraw, x: int, y: int) -> None:
        target.multiline_text(
            (x - self.bounds[0], y - self.bounds[1]),
            self.lines,
            fill="white",
            font=self.font,
            spacing=self.spacing,
        )


def load_logo(path: Path, limit: tuple[int, int]) -> Image.Image:
    """Load an authorized local PNG and bound its display dimensions."""
    with Image.open(path) as source:
        max_pixels = Image.MAX_IMAGE_PIXELS
        if max_pixels is not None and source.width * source.height > max_pixels:
            raise ValueError("The watermark exceeds Pillow's pixel limit")
        if source.format != "PNG" or ("A" not in source.getbands() and "transparency" not in source.info):
            raise ValueError("The watermark must be a PNG with transparency")
        logo = source.convert("RGBA")
    if not logo.getchannel("A").getbbox():
        raise ValueError("The watermark has no visible pixels")
    logo.thumbnail(limit, Image.Resampling.LANCZOS)
    return logo


def fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: Path,
    *,
    width: int,
    height: int,
    max_size: int,
    min_size: int,
) -> FittedText:
    """Wrap words at a legible font size and return their measured ink bounds."""
    words = text.split()
    if not words:
        raise ValueError("Text must contain at least one visible word")
    if not font_path.is_file():
        raise FileNotFoundError(f"Local brand font was not found: {font_path}")
    for size in range(max_size, min_size - 1, -1):
        font = ImageFont.truetype(str(font_path), size=size)
        if any(draw.textlength(word, font=font) > width for word in words):
            continue
        spacing = max(4, size // 6)
        lines = [words[0]]
        for word in words[1:]:
            candidate = f"{lines[-1]} {word}"
            if draw.textlength(candidate, font=font) <= width:
                lines[-1] = candidate
            else:
                lines.append(word)
        wrapped = "\n".join(lines)
        bounds = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=spacing)
        fitted = FittedText(wrapped, font, tuple(round(value) for value in bounds), spacing)
        if fitted.width <= width and fitted.height <= height:
            return fitted
    raise ValueError("Brand text does not fit at the minimum readable font size")
