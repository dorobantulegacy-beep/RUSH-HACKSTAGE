"""Cheap image measurements shared by offline fitting and photo selection."""

from __future__ import annotations

import io
import math
import statistics
import struct
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

try:
    import numpy as np
except ImportError:
    np = None

IMAGE_SUFFIXES = {".arw", ".bmp", ".dng", ".heic", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
FEATURE_NAMES = (
    "sharpness", "exposure", "contrast", "saturation", "center_energy",
    "red_share", "green_share", "blue_share", "warmth", "tint",
    "shadows", "highlights",
)


@dataclass(frozen=True, slots=True)
class PhotoFeatures:
    values: tuple[float, ...]
    dhash: int

    @property
    def sharpness(self) -> float:
        return self.values[0]

    @property
    def exposure(self) -> float:
        return self.values[1]

    @property
    def shadows(self) -> float:
        return self.values[-2]

    @property
    def highlights(self) -> float:
        return self.values[-1]


def _sony_preview(path: Path) -> tuple[bytes, int]:
    """Read the embedded JPEG and orientation without unpacking the sensor."""
    with path.open("rb") as stream:
        file_size = path.stat().st_size
        header = stream.read(8)
        order = {b"II": "<", b"MM": ">"}.get(header[:2])
        if order is None or len(header) != 8:
            raise OSError("Antet TIFF invalid")
        version, directory = struct.unpack(order + "HI", header[2:])
        if version != 42:
            raise OSError("Fișier ARW fără antet TIFF")
        orientation = 1
        for index in range(4):
            if not 8 <= directory <= file_size - 2:
                break
            stream.seek(directory)
            count = struct.unpack(order + "H", stream.read(2))[0]
            if count > 4096 or directory + 6 + 12 * count > file_size:
                break
            entries = stream.read(12 * count)
            tags: dict[int, int] = {}
            for entry in range(0, len(entries), 12):
                tag, kind, size = struct.unpack_from(order + "HHI", entries, entry)
                if tag in (274, 513, 514) and size == 1 and kind in (3, 4):
                    tags[tag] = struct.unpack_from(order + ("H" if kind == 3 else "I"), entries, entry + 8)[0]
            if index == 0:
                orientation = tags.get(274, 1)
            offset, length = tags.get(513, 0), tags.get(514, 0)
            if 0 < offset < file_size and 0 < length <= min(file_size - offset, 64 * 1024**2):
                stream.seek(offset)
                preview = stream.read(length)
                if preview.startswith(b"\xff\xd8"):
                    return preview, orientation
                stream.seek(directory + 2 + 12 * count)
            directory = struct.unpack(order + "I", stream.read(4))[0]
    raise OSError("Fișier ARW fără preview JPEG accesibil")


def load_photo(path: str | Path, max_dim: int, *, fast: bool = False) -> Image.Image:
    source = Path(path)
    orientation = 1
    image_source: Path | io.BytesIO = source
    if source.suffix.lower() == ".arw":
        preview, orientation = _sony_preview(source)
        image_source = io.BytesIO(preview)
    with Image.open(image_source) as original:
        if fast and original.format == "JPEG":
            size = max(original.size)
            draft_size = max_dim * 2
            original.draft("RGB", tuple(max(1, round(d * draft_size / size)) for d in original.size))
        exif_orientation = original.getexif().get(274, 1)
        image = original if fast and exif_orientation == 1 else ImageOps.exif_transpose(original)
        if exif_orientation == 1 and orientation in (3, 6, 8):
            operation = {
                3: Image.Transpose.ROTATE_180,
                6: Image.Transpose.ROTATE_270,
                8: Image.Transpose.ROTATE_90,
            }[orientation]
            image = image.transpose(operation)
        if image.mode != "RGB":
            image = image.convert("RGB")
        image.thumbnail(
            (max_dim, max_dim), Image.Resampling.BILINEAR if fast else Image.Resampling.LANCZOS
        )
        return image.copy() if image is original else image


def inspect_photo(path: str | Path) -> PhotoFeatures:
    image = load_photo(path, 128, fast=True)
    gray = image.convert("L")
    edges = list(gray.resize((9, 8), Image.Resampling.BILINEAR).getdata())
    dhash = 0
    for row in range(8):
        for col in range(8):
            index = row * 9 + col
            dhash = (dhash << 1) | (edges[index] > edges[index + 1])
    values = _measure(image, gray) if np is not None else _measure_without_numpy(image, gray)
    return PhotoFeatures(values, dhash)


def _measure(image: Image.Image, gray: Image.Image) -> tuple[float, ...]:
    luma = np.asarray(gray, dtype=np.float32)
    rgb = np.asarray(image, dtype=np.float32)
    red, green, blue = np.moveaxis(rgb, -1, 0)
    maximum = np.maximum(np.maximum(red, green), blue)
    minimum = np.minimum(np.minimum(red, green), blue)
    saturation = np.mean((maximum - minimum) / np.maximum(maximum, 1.0))
    laplacian = 4 * luma[1:-1, 1:-1] - luma[:-2, 1:-1] - luma[2:, 1:-1] - luma[1:-1, :-2] - luma[1:-1, 2:]
    height, width = laplacian.shape
    energy = np.abs(laplacian)
    center = energy[height // 4:height - height // 4, width // 4:width - width // 4]
    return _assemble(
        math.log1p(float(laplacian.var())) if energy.size else 0.0, float(luma.mean()),
        float(luma.std()), float(saturation), float(center.sum()) / max(1.0, float(energy.sum())),
        tuple(float(v) for v in rgb.reshape(-1, 3).mean(axis=0)),
        float((luma <= 14).mean()), float((luma >= 244).mean()),
    )


def _measure_without_numpy(image: Image.Image, gray: Image.Image) -> tuple[float, ...]:
    luma = gray.tobytes()
    width, height = image.size
    energy_sum = center_sum = 0
    laplacian = []
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            index = y * width + x
            value = (4 * luma[index] - luma[index-width] - luma[index+width]
                     - luma[index-1] - luma[index+1])
            laplacian.append(value)
            energy_sum += abs(value)
            if ((height - 2) // 4 <= y - 1 < (height - 2) - (height - 2) // 4
                    and (width - 2) // 4 <= x - 1 < (width - 2) - (width - 2) // 4):
                center_sum += abs(value)
    pixels = tuple(zip(*image.getdata()))
    saturation = statistics.fmean(
        (max(pixel) - min(pixel)) / max(1, max(pixel)) for pixel in zip(*pixels)
    )
    return _assemble(
        math.log1p(statistics.pvariance(laplacian)) if laplacian else 0.0,
        statistics.fmean(luma), statistics.pstdev(luma), saturation,
        center_sum / max(1, energy_sum), tuple(statistics.fmean(c) for c in pixels),
        sum(p <= 14 for p in luma) / len(luma), sum(p >= 244 for p in luma) / len(luma),
    )


def _assemble(
    sharpness: float, exposure: float, contrast: float, saturation: float, center: float,
    channels: tuple[float, ...], shadows: float, highlights: float,
) -> tuple[float, ...]:
    red, green, blue = channels
    total = max(1.0, red + green + blue)
    return (
        sharpness, exposure / 255, contrast / 255, saturation, center,
        red / total, green / total, blue / total, (red - blue) / 255,
        ((red + blue) / 2 - green) / 255, shadows, highlights,
    )
