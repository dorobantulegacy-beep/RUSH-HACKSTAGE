"""Render a version of a RUSH photo carousel from resolved local originals."""

import io
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageCms, ImageDraw, ImageEnhance, ImageOps

from ._branding import fit_text, load_logo


_LOG = logging.getLogger(__name__)
_SIZE = (1080, 1350)
_SAFE_MARGIN = 48
_CROP_CENTERS = {
    "center": (0.5, 0.5),
    "top": (0.5, 0.0),
    "left": (0.0, 0.5),
    "right": (1.0, 0.5),
}
_CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
_PRESETS = {
    "Stage Contrast": (1.12, 1.06, 1.00),
    "35mm Analog": (0.94, 0.90, 1.02),
    "Clean Editorial": (1.03, 0.98, 1.02),
    "Noir Backstage": (1.07, 0.00, 1.00),
}
_WARM_SHIFT = [round(16 * (value / 255) * (1 - value / 255)) for value in range(256)]
_WARM_LUT = (
    [min(255, value + shift) for value, shift in enumerate(_WARM_SHIFT)]
    + list(range(256))
    + [max(0, value - shift) for value, shift in enumerate(_WARM_SHIFT)]
)


class PhotoRenderError(RuntimeError):
    """The staged carousel could not be completed."""


@dataclass(frozen=True)
class CarouselPhoto:
    """An original path resolved by the caller and its preferred crop anchor."""

    path: Path
    crop_focus: str = "center"


def _check_pixel_limit(image: Image.Image) -> None:
    limit = Image.MAX_IMAGE_PIXELS
    if limit is not None and image.width * image.height > limit:
        raise PhotoRenderError("Image exceeds Pillow's pixel limit")


def _to_srgb(image: Image.Image) -> Image.Image:
    icc = image.info.get("icc_profile")
    if icc:
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            working = image if image.mode in ("RGB", "CMYK", "LAB", "L") else image.convert("RGB")
            return ImageCms.profileToProfile(working, source, ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (OSError, ImageCms.PyCMSError):
            _LOG.warning("Could not apply the embedded photo color profile")
    return image.convert("RGB")


def _crop_photo(photo: CarouselPhoto) -> Image.Image:
    if photo.path.suffix.lower() == ".arw":
        from ai_engine.photo_features import load_photo

        source_rgb = load_photo(photo.path, 2400)
        center = _CROP_CENTERS[photo.crop_focus]
        return ImageOps.fit(source_rgb, _SIZE, Image.Resampling.LANCZOS, centering=center)

    with Image.open(photo.path) as source:
        _check_pixel_limit(source)
        oriented = ImageOps.exif_transpose(source)
        center = _CROP_CENTERS[photo.crop_focus]
        has_alpha = "A" in oriented.getbands() or "transparency" in oriented.info
        if has_alpha:
            rgba = oriented.convert("RGBA")
            cropped = ImageOps.fit(rgba, _SIZE, Image.Resampling.LANCZOS, centering=center)
            rgb = _to_srgb(cropped)
            matte = Image.new("RGB", _SIZE, "white")
            matte.paste(rgb, mask=cropped.getchannel("A"))
            return matte
        if oriented.mode in ("RGB", "L", "CMYK"):
            cropped = ImageOps.fit(oriented, _SIZE, Image.Resampling.LANCZOS, centering=center)
            return _to_srgb(cropped)
        rgb = _to_srgb(oriented)
        return ImageOps.fit(rgb, _SIZE, Image.Resampling.LANCZOS, centering=center)


def _apply_preset(slide: Image.Image, preset: str) -> Image.Image:
    if preset == "35mm Analog":
        slide = slide.point(_WARM_LUT)
    contrast, saturation, brightness = _PRESETS[preset]
    slide = ImageEnhance.Contrast(slide).enhance(contrast)
    slide = ImageEnhance.Color(slide).enhance(saturation)
    return ImageEnhance.Brightness(slide).enhance(brightness)


def _watermark(slide: Image.Image, logo: Image.Image, position: str) -> None:
    x = slide.width - _SAFE_MARGIN - logo.width if position.endswith("right") else _SAFE_MARGIN
    y = slide.height - _SAFE_MARGIN - logo.height if position.startswith("bottom") else _SAFE_MARGIN
    slide.paste(logo, (x, y), mask=logo.getchannel("A"))


def _cover(slide: Image.Image, headline: str, font_path: Path, logo_height: int) -> None:
    bottom = slide.height - _SAFE_MARGIN - logo_height
    top = round(slide.height * 0.65)
    shade = Image.linear_gradient("L").resize((slide.width, slide.height - top))
    shade = shade.point([round(205 * (value / 255) ** 0.6) for value in range(256)])
    slide.paste("black", (0, top, slide.width, slide.height), shade)
    draw = ImageDraw.Draw(slide)
    fitted = fit_text(
        draw,
        headline,
        font_path,
        width=slide.width - 2 * _SAFE_MARGIN,
        height=bottom - top - _SAFE_MARGIN,
        max_size=84,
        min_size=32,
    )
    fitted.draw(draw, _SAFE_MARGIN, bottom - fitted.height)


def render_carousel(
    photos: Sequence[CarouselPhoto],
    destination: Path | str,
    *,
    preset: str = "Clean Editorial",
    logo_path: Path | None = None,
    watermark_position: str = "bottom-right",
    cover_headline: str | None = None,
    font_path: Path | None = None,
) -> tuple[Path, ...]:
    """Write 4–6 ordered JPEGs to a new directory and return their paths.

    The caller owns asset authorization and chooses a fresh destination for each
    version. The current version stays available if rendering a new one fails.
    """
    ordered = tuple(photos)
    if not 4 <= len(ordered) <= 6:
        raise ValueError("A carousel requires 4 to 6 photos")
    if preset not in _PRESETS:
        raise ValueError(f"Unknown visual preset: {preset}")
    if watermark_position not in _CORNERS:
        raise ValueError(f"Unknown watermark position: {watermark_position}")
    if cover_headline and font_path is None:
        raise ValueError("Provide a local brand font for the cover headline")
    for photo in ordered:
        if photo.crop_focus not in _CROP_CENTERS:
            raise ValueError(f"Unknown crop focus: {photo.crop_focus}")

    output = Path(destination).absolute()
    if os.path.lexists(output):
        raise FileExistsError(f"Carousel destination already exists: {output}")
    names = tuple(f"slide_{index:02}.jpg" for index in range(1, len(ordered) + 1))
    try:
        try:
            logo = load_logo(logo_path, (180, 90)) if logo_path is not None else None
        except ValueError as exc:
            raise PhotoRenderError(str(exc)) from exc
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent, prefix=".rush-carousel-") as workdir:
            staged = Path(workdir) / "slides"
            staged.mkdir()
            for index, (photo, name) in enumerate(zip(ordered, names, strict=True)):
                try:
                    slide = _apply_preset(_crop_photo(photo), preset)
                    if index == 0 and cover_headline and font_path is not None:
                        reserve = logo.height + 16 if logo is not None and watermark_position.startswith("bottom") else 0
                        _cover(slide, cover_headline, font_path, reserve)
                    if logo is not None:
                        _watermark(slide, logo, watermark_position)
                    slide.save(staged / name, format="JPEG", quality=90)
                except (OSError, Image.DecompressionBombError) as exc:
                    raise PhotoRenderError(f"Could not render {name} from {photo.path.name}: {exc}") from exc
            staged.rename(output)
    except (OSError, Image.DecompressionBombError) as exc:
        raise PhotoRenderError(f"Could not publish carousel {output.name}: {exc}") from exc
    return tuple(output / name for name in names)


# Edits render a new snapshot through the same path as the initial carousel.
rerender_carousel = render_carousel
